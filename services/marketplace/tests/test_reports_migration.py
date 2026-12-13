import os
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import delete, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import create_database_engine, database_url
from app.models.listing import Listing
from app.models.region import Region
from app.models.report import Report
from app.models.user import User

CONFIG_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"
BEFORE = "0007_users_sign_in"
REPORTS = "0008_create_reports"


def run_command(connection, operation, *args):
    config = Config(str(CONFIG_PATH))
    config.attributes["connection"] = connection
    operation(config, *args)


class ReportsMigrationSQLTests(unittest.TestCase):
    def test_upgrade_generates_reports_table_without_database_access(self):
        output = StringIO()
        config = Config(str(CONFIG_PATH), output_buffer=output)
        with (
            patch.dict(os.environ, {"PGPASSWORD": "offline-only"}),
            redirect_stderr(StringIO()),
        ):
            command.upgrade(config, f"{BEFORE}:{REPORTS}", sql=True)
        sql = output.getvalue()
        self.assertIn("CREATE TABLE reports", sql)
        self.assertIn("id UUID DEFAULT gen_random_uuid() NOT NULL", sql)
        self.assertIn("uq_reports_reporter_listing", sql)
        self.assertIn("ck_reports_reason", sql)
        self.assertIn("ck_reports_status", sql)
        self.assertIn("FOREIGN KEY(reporter_id) REFERENCES users (id)", sql)
        self.assertIn(
            "FOREIGN KEY(listing_id) REFERENCES listings (id) ON DELETE CASCADE", sql
        )
        self.assertIn("ix_reports_status_created_at", sql)
        self.assertIn(REPORTS, sql)
        self.assertNotIn("CREATE TABLE users", sql)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test the reports migration against PostgreSQL",
)
class ReportsMigrationDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # All DDL and test rows are confined to this uniquely named schema.
        self.schema = "test_reports_" + uuid4().hex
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

    async def test_report_defaults_constraints_cascade_and_downgrade(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)

            publisher_id = await connection.scalar(
                insert(User).values(username="publisher").returning(User.id)
            )
            reporter_id = await connection.scalar(
                insert(User).values(username="reporter").returning(User.id)
            )
            region_id = await connection.scalar(
                insert(Region)
                .values(city="Boston", state_code="MA")
                .returning(Region.id)
            )
            listing_values = {
                "title": "Chair",
                "publisher_id": publisher_id,
                "region_id": region_id,
            }
            listing_id = await connection.scalar(
                insert(Listing).values(**listing_values).returning(Listing.id)
            )
            other_id = await connection.scalar(
                insert(Listing).values(**listing_values).returning(Listing.id)
            )
            await connection.commit()

            # Raw SQL verifies the database defaults, independently of Python's.
            report = (
                (
                    await connection.execute(
                        text(
                            "INSERT INTO reports (reporter_id, listing_id, reason) "
                            "VALUES (:reporter_id, :listing_id, 'scam') RETURNING *"
                        ),
                        {"reporter_id": reporter_id, "listing_id": listing_id},
                    )
                )
                .mappings()
                .one()
            )
            self.assertEqual(report["id"].version, 4)
            self.assertEqual(report["status"], "open")
            self.assertIsNone(report["note"])
            self.assertIsNotNone(report["created_at"].tzinfo)
            await connection.commit()

            good = {
                "reporter_id": reporter_id,
                "listing_id": other_id,
                "reason": "other",
            }
            rejected = (
                # One report per user per listing.
                good | {"listing_id": listing_id},
                good | {"reason": "boring"},
                good | {"status": "closed"},
                good | {"reporter_id": uuid4()},
                good | {"listing_id": uuid4()},
            )
            for values in rejected:
                with self.subTest(values=values):
                    with self.assertRaises(IntegrityError):
                        await connection.execute(insert(Report).values(**values))
                    await connection.rollback()

            # Another user may report the same listing.
            await connection.execute(
                insert(Report).values(
                    reporter_id=publisher_id, listing_id=listing_id, reason="other"
                )
            )
            await connection.execute(insert(Report).values(**good))
            await connection.commit()

            # A user with reports cannot be deleted from under them.
            with self.assertRaises(IntegrityError):
                await connection.execute(delete(User).where(User.id == reporter_id))
            await connection.rollback()

            # Deleting a listing deletes its reports, and only its reports.
            await connection.execute(delete(Listing).where(Listing.id == listing_id))
            remaining = (await connection.scalars(select(Report.listing_id))).all()
            self.assertEqual(remaining, [other_id])
            await connection.commit()

            await connection.run_sync(run_command, command.downgrade, BEFORE)
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('reports')"))
            )
            self.assertEqual(
                await connection.scalar(text("SELECT count(*) FROM users")), 2
            )
            await connection.rollback()
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)
