import os
import unittest
from contextlib import redirect_stderr
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import create_database_engine, database_url
from app.models.listing import Listing
from app.models.proposal import Proposal
from app.models.region import Region
from app.models.user import User

CONFIG_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"
BEFORE = "0012_create_chatroom"
PROPOSALS = "0013_create_proposals"
STATUSES = ("pending", "accepted", "rejected", "withdrawn", "outofstock")
METHODS = ("pickup", "dropoff", "delivery")


def run_command(connection, operation, *args):
    config = Config(str(CONFIG_PATH))
    config.attributes["connection"] = connection
    operation(config, *args)


class ProposalsMigrationSQLTests(unittest.TestCase):
    def test_upgrade_generates_proposals_table_without_database_access(self):
        output = StringIO()
        config = Config(str(CONFIG_PATH), output_buffer=output)
        with (
            patch.dict(os.environ, {"PGPASSWORD": "offline-only"}),
            redirect_stderr(StringIO()),
        ):
            command.upgrade(config, f"{BEFORE}:{PROPOSALS}", sql=True)
        sql = output.getvalue()
        self.assertIn("CREATE TABLE proposals", sql)
        self.assertIn("id UUID DEFAULT gen_random_uuid() NOT NULL", sql)
        self.assertIn("quantity INTEGER NOT NULL", sql)
        self.assertIn("total_price NUMERIC(12, 2) NOT NULL", sql)
        self.assertIn("status TEXT DEFAULT 'pending' NOT NULL", sql)
        self.assertIn("ck_proposals_quantity_positive", sql)
        self.assertIn("ck_proposals_total_price_nonnegative", sql)
        self.assertIn("ck_proposals_logistic_method", sql)
        self.assertIn("ck_proposals_status", sql)
        self.assertIn("FOREIGN KEY(listing_id) REFERENCES listings (id)", sql)
        self.assertIn("FOREIGN KEY(buyer_id) REFERENCES users (id)", sql)
        # A proposal may be the record of a deal, so nothing deletes it in passing.
        self.assertNotIn("ON DELETE CASCADE", sql)
        self.assertIn("ix_proposals_listing_id_status", sql)
        self.assertIn("ix_proposals_buyer_id_updated_at", sql)
        self.assertIn(PROPOSALS, sql)
        self.assertNotIn("CREATE TABLE messages", sql)

    def test_downgrade_generates_sql_that_drops_only_proposals(self):
        output = StringIO()
        config = Config(str(CONFIG_PATH), output_buffer=output)
        with (
            patch.dict(os.environ, {"PGPASSWORD": "offline-only"}),
            redirect_stderr(StringIO()),
        ):
            command.downgrade(config, f"{PROPOSALS}:{BEFORE}", sql=True)
        sql = output.getvalue()
        self.assertIn("DROP TABLE proposals", sql)
        self.assertEqual(sql.count("DROP TABLE"), 1)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test the proposals migration against PostgreSQL",
)
class ProposalsMigrationDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # All DDL and test rows are confined to this uniquely named schema.
        self.schema = "test_proposals_" + uuid4().hex
        self.admin = create_database_engine()
        self.addAsyncCleanup(self.admin.dispose)
        async with self.admin.begin() as connection:
            await connection.execute(CreateSchema(self.schema))
        self.addAsyncCleanup(self.drop_schema)
        self.engine = create_async_engine(
            database_url(),
            connect_args={
                "connect_timeout": 5,
                "options": f"-csearch_path={self.schema}",
            },
        )
        self.addAsyncCleanup(self.engine.dispose)

    async def drop_schema(self):
        async with self.admin.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def add_people_and_listings(self, connection):
        seller_id = await connection.scalar(
            insert(User).values(username="seller").returning(User.id)
        )
        buyer_id = await connection.scalar(
            insert(User).values(username="buyer").returning(User.id)
        )
        region_id = await connection.scalar(
            insert(Region).values(city="Boston", state_code="MA").returning(Region.id)
        )
        listing_values = {
            "title": "Chair",
            "publisher_id": seller_id,
            "region_id": region_id,
            "quantity": 3,
        }
        listing_id = await connection.scalar(
            insert(Listing).values(**listing_values).returning(Listing.id)
        )
        other_id = await connection.scalar(
            insert(Listing).values(**listing_values).returning(Listing.id)
        )
        await connection.commit()
        return seller_id, buyer_id, listing_id, other_id

    async def test_upgrade_from_previous_revision_keeps_existing_rows(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, BEFORE)
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('proposals')"))
            )
            await self.add_people_and_listings(connection)

            await connection.run_sync(run_command, command.upgrade, PROPOSALS)
            await connection.commit()
            self.assertIsNotNone(
                await connection.scalar(text("SELECT to_regclass('proposals')"))
            )
            counts = {
                table: await connection.scalar(text(f"SELECT count(*) FROM {table}"))
                for table in ("users", "listings", "regions", "proposals")
            }
            self.assertEqual(
                counts, {"users": 2, "listings": 2, "regions": 1, "proposals": 0}
            )
            self.assertEqual(
                await connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                ),
                PROPOSALS,
            )
            # Compare metadata only at the latest migration, including later tables.
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)

    async def test_proposal_defaults_constraints_and_downgrade(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)
            (
                seller_id,
                buyer_id,
                listing_id,
                other_id,
            ) = await self.add_people_and_listings(connection)

            # Raw SQL verifies the database defaults, independently of Python's.
            proposal = (
                (
                    await connection.execute(
                        text(
                            "INSERT INTO proposals "
                            "(listing_id, buyer_id, quantity, total_price, "
                            "logistic_method) VALUES "
                            "(:listing_id, :buyer_id, 2, 39.999, 'pickup') RETURNING *"
                        ),
                        {"listing_id": listing_id, "buyer_id": buyer_id},
                    )
                )
                .mappings()
                .one()
            )
            self.assertEqual(proposal["id"].version, 4)
            self.assertEqual(proposal["status"], "pending")
            self.assertIsNone(proposal["comment"])
            # Money is stored to the cent.
            self.assertEqual(proposal["total_price"], Decimal("40.00"))
            self.assertIsNotNone(proposal["created_at"].tzinfo)
            self.assertEqual(proposal["updated_at"], proposal["created_at"])
            await connection.commit()

            good = {
                "listing_id": listing_id,
                "buyer_id": buyer_id,
                "quantity": 1,
                "total_price": Decimal("20.00"),
                "logistic_method": "delivery",
            }
            rejected = (
                good | {"quantity": 0},
                good | {"quantity": -1},
                good | {"total_price": Decimal("-0.01")},
                good | {"logistic_method": "mail"},
                good | {"status": "cancelled"},
                good | {"listing_id": uuid4()},
                good | {"buyer_id": uuid4()},
                good | {"quantity": None},
                good | {"total_price": None},
                good | {"logistic_method": None},
            )
            for values in rejected:
                with self.subTest(values=values):
                    with self.assertRaises(IntegrityError):
                        await connection.execute(insert(Proposal).values(**values))
                    await connection.rollback()

            # More than 12 digits does not fit in the price column.
            with self.assertRaises(DataError):
                await connection.execute(
                    insert(Proposal).values(
                        **good | {"total_price": Decimal("12345678901.00")}
                    )
                )
            await connection.rollback()

            # Every status and logistics method in the design is accepted, a free
            # offer is allowed, and a buyer may have several proposals on a listing.
            for status in STATUSES:
                await connection.execute(
                    insert(Proposal).values(**good | {"status": status})
                )
            for method in METHODS:
                await connection.execute(
                    insert(Proposal).values(**good | {"logistic_method": method})
                )
            await connection.execute(
                insert(Proposal).values(
                    **good | {"total_price": Decimal("0"), "comment": "Free?"}
                )
            )
            await connection.commit()
            on_listing = await connection.scalar(
                text(
                    "SELECT count(*) FROM proposals "
                    "WHERE listing_id = :id AND buyer_id = :buyer"
                ),
                {"id": listing_id, "buyer": buyer_id},
            )
            self.assertEqual(on_listing, 1 + len(STATUSES) + len(METHODS) + 1)

            # Changing the status through the model moves updated_at forward.
            await connection.execute(
                update(Proposal)
                .where(Proposal.id == proposal["id"])
                .values(status="accepted")
            )
            await connection.commit()
            changed = (
                await connection.execute(
                    select(
                        Proposal.status, Proposal.created_at, Proposal.updated_at
                    ).where(Proposal.id == proposal["id"])
                )
            ).one()
            self.assertEqual(changed.status, "accepted")
            self.assertEqual(changed.created_at, proposal["created_at"])
            self.assertGreater(changed.updated_at, proposal["updated_at"])

            # A listing or a buyer with proposals cannot be deleted from under them.
            for statement in (
                delete(Listing).where(Listing.id == listing_id),
                delete(User).where(User.id == buyer_id),
            ):
                with self.assertRaises(IntegrityError):
                    await connection.execute(statement)
                await connection.rollback()
            # A listing without proposals is unaffected.
            await connection.execute(delete(Listing).where(Listing.id == other_id))
            await connection.commit()

            await connection.run_sync(run_command, command.downgrade, BEFORE)
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('proposals')"))
            )
            self.assertEqual(
                await connection.scalar(text("SELECT count(*) FROM users")), 2
            )
            self.assertEqual(
                await connection.scalar(text("SELECT count(*) FROM listings")), 1
            )
            for kept in ("reports", "conversations", "messages"):
                self.assertIsNotNone(
                    await connection.scalar(text(f"SELECT to_regclass('{kept}')"))
                )
            await connection.rollback()
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)
