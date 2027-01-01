import os
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import insert, select, text, update
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import create_database_engine, create_session_factory, database_url
from app.models.listing import Listing
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from app.models.user import User

CONFIG_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"
HEAD = "0019_merge_seller_semantic"


def run_command(connection, operation, *args):
    config = Config(str(CONFIG_PATH))
    config.attributes["connection"] = connection
    operation(config, *args)


class MigrationSQLTests(unittest.TestCase):
    def test_upgrade_generates_sql_without_database_access(self):
        output = StringIO()
        config = Config(str(CONFIG_PATH), output_buffer=output)
        with (
            patch.dict(os.environ, {"PGPASSWORD": "offline-only"}),
            redirect_stderr(StringIO()),
        ):
            command.upgrade(config, "head", sql=True)
        sql = output.getvalue()
        self.assertIn("CREATE TABLE listings", sql)
        self.assertIn("NUMERIC(12, 2)", sql)
        self.assertIn("TIMESTAMP WITH TIME ZONE", sql)
        self.assertIn("ck_listings_price_nonnegative", sql)
        self.assertIn("created_at DESC, id DESC", sql)
        self.assertIn("CREATE TABLE users", sql)
        self.assertIn("CREATE TABLE seed_credentials", sql)
        self.assertIn("CREATE TABLE listing_creations", sql)
        self.assertIn("PRIMARY KEY (publisher_id, idempotency_key)", sql)
        self.assertIn("response JSONB", sql)
        self.assertIn("passcode TEXT NOT NULL", sql)
        self.assertIn(
            "FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE", sql
        )
        self.assertIn("id UUID DEFAULT gen_random_uuid() NOT NULL", sql)
        self.assertIn("UNIQUE (username)", sql)
        self.assertIn("FOREIGN KEY(publisher_id) REFERENCES users (id)", sql)
        self.assertIn("CREATE TABLE regions", sql)
        self.assertIn("UNIQUE NULLS NOT DISTINCT (state_code, city, postal_code)", sql)
        self.assertIn("postal_code TEXT", sql)
        self.assertIn("FOREIGN KEY(region_id) REFERENCES regions (id)", sql)
        self.assertIn("CREATE TABLE listing_images", sql)
        self.assertIn("CREATE TABLE listing_logistics", sql)
        self.assertIn("UNIQUE (listing_id, method)", sql)
        self.assertIn("ck_listing_logistics_method", sql)
        self.assertIn("ck_listing_logistics_distance", sql)
        self.assertIn("UNIQUE (listing_id, position)", sql)
        self.assertIn("CHECK (position >= 0)", sql)
        self.assertIn(
            "FOREIGN KEY(listing_id) REFERENCES listings (id) ON DELETE CASCADE", sql
        )
        for column in ("id", "publisher_id", "region_id"):
            self.assertIn(f"ALTER COLUMN {column} TYPE UUID USING {column}::uuid", sql)
        for table in ("conversations", "conversation_participants", "messages"):
            self.assertIn(f"CREATE TABLE {table}", sql)
        self.assertIn("UNIQUE (user_low_id, user_high_id)", sql)
        self.assertIn("CHECK (user_low_id < user_high_id)", sql)
        self.assertIn("PRIMARY KEY (conversation_id, user_id)", sql)
        self.assertIn("UNIQUE (conversation_id, seq)", sql)
        self.assertIn("UNIQUE (conversation_id, sender_id, client_idem_id)", sql)
        self.assertIn("CREATE TABLE proposals", sql)
        self.assertIn("ADD COLUMN listing_context JSONB", sql)
        self.assertIn("CREATE TABLE proposal_creations", sql)
        self.assertIn("CREATE EXTENSION IF NOT EXISTS pg_search", sql)
        self.assertIn("CREATE EXTENSION IF NOT EXISTS vector", sql)
        self.assertIn("CREATE INDEX ix_listings_bm25", sql)
        self.assertIn("CREATE TABLE listing_embeddings", sql)
        self.assertIn("CREATE INDEX ix_listing_embeddings_cosine", sql)
        self.assertIn("CREATE TABLE listing_embedding_jobs", sql)
        self.assertIn("CREATE TRIGGER listing_embedding_outbox", sql)
        self.assertIn(HEAD, sql)


class RegionLabelTests(unittest.TestCase):
    def test_label_preserves_leading_zero_in_postal_code(self):
        region = Region(city="Boston", state_code="MA", postal_code="02108")
        self.assertEqual(region.label, "Boston, MA, 02108")

    def test_label_without_postal_code(self):
        region = Region(city="Boston", state_code="MA")
        self.assertEqual(region.label, "Boston, MA")


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test migrations against PostgreSQL",
)
class MigrationDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # All DDL and test rows are confined to this uniquely named schema.
        self.schema = "test_migrations_" + uuid4().hex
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

    async def test_merge_upgrades_each_deployed_branch(self):
        for branch in (
            "0014_conversation_listing",
            "0014_proposal_creations",
            "0016_seller_proposal_actions",
            "0016_search_bm25",
            "0017_merge_seller_search",
            "0018_search_jobs",
        ):
            with self.subTest(branch=branch):
                async with self.engine.connect() as connection:
                    await connection.run_sync(run_command, command.upgrade, branch)
                    await connection.run_sync(run_command, command.upgrade, "head")
                    revisions = (
                        (
                            await connection.execute(
                                text("SELECT version_num FROM alembic_version")
                            )
                        )
                        .scalars()
                        .all()
                    )
                    self.assertEqual(revisions, [HEAD])
                    for relation in (
                        "proposal_acceptances",
                        "ix_listings_bm25",
                        "listing_embeddings",
                        "listing_embedding_jobs",
                    ):
                        self.assertIsNotNone(
                            await connection.scalar(
                                text("SELECT to_regclass(:name)"), {"name": relation}
                            )
                        )
                    self.assertIsNotNone(
                        await connection.scalar(
                            text("SELECT to_regclass('proposal_creations')")
                        )
                    )
                    self.assertEqual(
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM information_schema.columns WHERE table_schema = :schema AND table_name = 'conversations' AND column_name = 'listing_context'"
                            ),
                            {"schema": self.schema},
                        ),
                        1,
                    )
                    await connection.rollback()
                    await connection.run_sync(run_command, command.downgrade, "base")

    async def test_idempotency_migration_downgrade_preserves_existing_tables(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(
                run_command, command.downgrade, "0008_seed_credentials"
            )
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('listing_creations')"))
            )
            self.assertIsNotNone(
                await connection.scalar(text("SELECT to_regclass('listings')"))
            )
            await connection.rollback()
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)

    async def test_migration_upgrade_constraints_downgrade_and_reapply(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(
                run_command, command.upgrade, "0001_create_listings"
            )
            await connection.run_sync(
                run_command, command.upgrade, "0002_users_uuid_ids"
            )
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)

            # Raw SQL verifies the database default, independently of Python defaults.
            user = (
                (
                    await connection.execute(
                        text(
                            "INSERT INTO users (username) VALUES ('publisher') RETURNING *"
                        )
                    )
                )
                .mappings()
                .one()
            )
            self.assertIsInstance(user["id"], UUID)
            self.assertEqual(user["id"].version, 4)
            self.assertIsNotNone(user["created_at"].tzinfo)
            self.assertIsNotNone(user["updated_at"].tzinfo)
            region = (
                (
                    await connection.execute(
                        text(
                            "INSERT INTO regions (city, state_code, postal_code) "
                            "VALUES ('Boston', 'MA', '02108') RETURNING *"
                        )
                    )
                )
                .mappings()
                .one()
            )
            self.assertIsInstance(region["id"], UUID)
            self.assertEqual(region["id"].version, 4)
            self.assertEqual(region["postal_code"], "02108")
            self.assertIsNotNone(region["created_at"].tzinfo)
            self.assertIsNotNone(region["updated_at"].tzinfo)
            values = {
                "title": "Example listing",
                "publisher_id": user["id"],
                "region_id": region["id"],
            }
            row = (
                (
                    await connection.execute(
                        insert(Listing).values(**values).returning(Listing.__table__)
                    )
                )
                .mappings()
                .one()
            )
            listing_id = row["id"]
            self.assertIsInstance(listing_id, UUID)
            self.assertEqual(listing_id.version, 4)
            self.assertEqual(row["price"], Decimal("0.00"))
            self.assertEqual(row["quantity"], 1)
            self.assertEqual(row["status"], "available")
            self.assertIsNone(row["description"])
            self.assertIsNotNone(row["created_at"].tzinfo)
            raw_id = await connection.scalar(
                text(
                    "INSERT INTO listings (title, publisher_id, region_id) "
                    "VALUES ('SQL listing', :publisher, :region) RETURNING id"
                ),
                {"publisher": user["id"], "region": region["id"]},
            )
            self.assertEqual(raw_id.version, 4)
            self.assertNotEqual(raw_id, listing_id)
            await connection.commit()

            for invalid in (
                {"price": -1},
                {"quantity": -1},
                {"status": "invalid"},
                {"title": None},
                {"publisher_id": uuid4()},
                {"region_id": uuid4()},
                {"region_id": None},
            ):
                with self.subTest(invalid=invalid), self.assertRaises(IntegrityError):
                    async with connection.begin_nested():
                        await connection.execute(
                            insert(Listing).values(**(values | invalid))
                        )
            for username in ("publisher", None):
                with self.subTest(username=username), self.assertRaises(IntegrityError):
                    async with connection.begin_nested():
                        await connection.execute(insert(User).values(username=username))
            with self.assertRaises(IntegrityError):
                async with connection.begin_nested():
                    await connection.execute(
                        User.__table__.delete().where(User.id == user["id"])
                    )
            with self.assertRaises(IntegrityError):
                async with connection.begin_nested():
                    await connection.execute(
                        Region.__table__.delete().where(Region.id == region["id"])
                    )
            for invalid in ({"city": None}, {"state_code": None}):
                with self.subTest(region=invalid), self.assertRaises(IntegrityError):
                    async with connection.begin_nested():
                        await connection.execute(
                            insert(Region).values(
                                **({"city": "Boston", "state_code": "MA"} | invalid)
                            )
                        )
            no_postal_code = (
                (
                    await connection.execute(
                        insert(Region)
                        .values(city="Boston", state_code="MA")
                        .returning(Region.__table__)
                    )
                )
                .mappings()
                .one()
            )
            self.assertIsNone(no_postal_code["postal_code"])

            status_ids = {}
            for status in ("available", "hidden", "sold", "archived"):
                status_ids[status] = await connection.scalar(
                    insert(Listing)
                    .values(**(values | {"status": status, "price": Decimal("12.34")}))
                    .returning(Listing.id)
                )
            old_time = datetime(2000, 1, 1, tzinfo=timezone.utc)
            for model, row_id, changes in (
                (Listing, listing_id, {"title": "Updated title"}),
                (User, user["id"], {"username": "updated"}),
                (Region, region["id"], {"city": "Cambridge"}),
            ):
                await connection.execute(
                    text(
                        f"UPDATE {model.__tablename__} SET updated_at = :old_time WHERE id = :id"
                    ),
                    {"old_time": old_time, "id": row_id},
                )
                await connection.execute(
                    update(model).where(model.id == row_id).values(**changes)
                )
                timestamp = await connection.scalar(
                    select(model.updated_at).where(model.id == row_id)
                )
                self.assertGreater(timestamp, old_time)
            self.assertEqual(
                await connection.scalar(
                    select(Listing.price).where(Listing.id == status_ids["sold"])
                ),
                Decimal("12.34"),
            )
            await connection.commit()

            await connection.run_sync(
                run_command, command.downgrade, "0002_users_uuid_ids"
            )
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('regions')"))
            )
            self.assertEqual(
                await connection.scalar(
                    select(Listing.region_id).where(Listing.id == listing_id)
                ),
                region["id"],
            )
            await connection.rollback()
            await connection.run_sync(
                run_command, command.downgrade, "0001_create_listings"
            )
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('users')"))
            )
            self.assertEqual(
                await connection.scalar(
                    text("SELECT id FROM listings WHERE title = 'Updated title'")
                ),
                str(listing_id),
            )
            await connection.rollback()
            await connection.run_sync(run_command, command.downgrade, "base")
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('listings')"))
            )
            await connection.rollback()
            await connection.run_sync(run_command, command.upgrade, "head")
            revision = await connection.scalar(
                text("SELECT version_num FROM alembic_version")
            )
            self.assertEqual(revision, HEAD)

    async def test_orm_creates_uuid_records_and_loads_listing_relationships(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, "head")
        sessions = create_session_factory(self.engine)
        async with sessions() as session:
            publisher = User(username="emma")
            region = Region(city="Boston", state_code="MA", postal_code="02108")
            listing = Listing(title="Chair", publisher=publisher, region=region)
            session.add(listing)
            await session.commit()
            self.assertEqual(publisher.id.version, 4)
            self.assertEqual(region.id.version, 4)
            self.assertEqual(listing.id.version, 4)
            self.assertEqual(listing.publisher_id, publisher.id)
            self.assertEqual(listing.region_id, region.id)
            listing_id = listing.id
        async with sessions() as session:
            listing = await session.scalar(
                select(Listing)
                .options(joinedload(Listing.publisher), joinedload(Listing.region))
                .where(Listing.id == listing_id)
            )
            self.assertEqual(listing.publisher.username, "emma")
            self.assertEqual(listing.region.postal_code, "02108")
            self.assertEqual(listing.region.label, "Boston, MA, 02108")

    async def test_legacy_ids_fail_without_losing_existing_rows(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(
                run_command, command.upgrade, "0001_create_listings"
            )
            await connection.execute(
                text(
                    "INSERT INTO listings (id, title, publisher_id, region_id) "
                    "VALUES ('legacy-listing', 'Existing listing', 'publisher', 'region')"
                )
            )
            await connection.commit()
            with self.assertRaises(DataError):
                await connection.run_sync(run_command, command.upgrade, "head")
            await connection.rollback()
            self.assertEqual(
                await connection.scalar(text("SELECT id FROM listings")),
                "legacy-listing",
            )
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('users')"))
            )
            self.assertEqual(
                await connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                ),
                "0001_create_listings",
            )

    async def test_listing_image_constraints_defaults_cascade_and_downgrade(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(
                run_command, command.upgrade, "0003_create_regions"
            )
            publisher_id = await connection.scalar(
                insert(User).values(username="publisher").returning(User.id)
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
            await connection.run_sync(run_command, command.upgrade, "head")

            image = (
                (
                    await connection.execute(
                        text(
                            "INSERT INTO listing_images (listing_id, url, position) "
                            "VALUES (:listing_id, 'https://example.com/cover.jpg', 0) RETURNING *"
                        ),
                        {"listing_id": listing_id},
                    )
                )
                .mappings()
                .one()
            )
            self.assertIsInstance(image["id"], UUID)
            self.assertEqual(image["id"].version, 4)
            self.assertIsNotNone(image["created_at"].tzinfo)
            self.assertIsNotNone(image["updated_at"].tzinfo)
            values = {
                "listing_id": listing_id,
                "url": "https://example.com/extra.jpg",
                "position": 1,
            }
            for invalid in (
                {"position": 0},
                {"position": -1},
                {"position": None},
                {"url": None},
                {"listing_id": uuid4()},
                {"listing_id": None},
            ):
                with self.subTest(image=invalid), self.assertRaises(IntegrityError):
                    async with connection.begin_nested():
                        await connection.execute(
                            insert(ListingImage).values(**(values | invalid))
                        )
            # Positions are unique within a listing; different listings may use zero.
            await connection.execute(
                insert(ListingImage).values(
                    **(values | {"listing_id": other_id, "position": 0})
                )
            )
            old_time = datetime(2000, 1, 1, tzinfo=timezone.utc)
            await connection.execute(
                text("UPDATE listing_images SET updated_at = :old_time WHERE id = :id"),
                {"old_time": old_time, "id": image["id"]},
            )
            await connection.execute(
                update(ListingImage)
                .where(ListingImage.id == image["id"])
                .values(url="https://example.com/updated.jpg")
            )
            self.assertGreater(
                await connection.scalar(
                    select(ListingImage.updated_at).where(
                        ListingImage.id == image["id"]
                    )
                ),
                old_time,
            )
            await connection.execute(
                text("DELETE FROM listings WHERE id = :id"), {"id": listing_id}
            )
            self.assertIsNone(
                await connection.scalar(
                    select(ListingImage.id).where(ListingImage.listing_id == listing_id)
                )
            )
            self.assertIsNotNone(
                await connection.scalar(
                    select(ListingImage.id).where(ListingImage.listing_id == other_id)
                )
            )
            await connection.commit()

            await connection.run_sync(
                run_command, command.downgrade, "0003_create_regions"
            )
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('listing_images')"))
            )
            self.assertEqual(
                await connection.scalar(
                    select(Listing.id).where(Listing.id == other_id)
                ),
                other_id,
            )
            await connection.rollback()
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)

    async def test_orm_orders_images_selects_cover_and_deletes_orphans(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, "head")
        sessions = create_session_factory(self.engine)
        async with sessions() as session:
            listing = Listing(
                title="Chair",
                publisher=User(username="publisher"),
                region=Region(city="Boston", state_code="MA"),
                images=[
                    ListingImage(url="https://example.com/second.jpg", position=2),
                    ListingImage(url="https://example.com/cover.jpg", position=0),
                ],
            )
            empty_listing = Listing(title="No images", images=[])
            self.assertIsNone(empty_listing.cover_image)
            self.assertEqual(listing.cover_image, "https://example.com/cover.jpg")
            session.add(listing)
            await session.commit()
            listing_id = listing.id
            for image in listing.images:
                self.assertEqual(image.id.version, 4)
                self.assertEqual(image.listing_id, listing_id)
                self.assertIs(image.listing, listing)

        async with sessions() as session:
            listing = await session.scalar(
                select(Listing)
                .options(selectinload(Listing.images))
                .where(Listing.id == listing_id)
            )
            self.assertEqual([image.position for image in listing.images], [0, 2])
            self.assertEqual(listing.cover_image, "https://example.com/cover.jpg")
            removed = listing.images.pop(0)
            await session.commit()
            self.assertIsNone(
                await session.scalar(
                    select(ListingImage.id).where(ListingImage.id == removed.id)
                )
            )
            self.assertEqual(listing.cover_image, "https://example.com/second.jpg")

    async def test_logistics_constraints_defaults_cascade_and_downgrade(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(
                run_command, command.upgrade, "0004_create_listing_images"
            )
            publisher_id = await connection.scalar(
                insert(User).values(username="publisher").returning(User.id)
            )
            region_id = await connection.scalar(
                insert(Region)
                .values(city="Boston", state_code="MA")
                .returning(Region.id)
            )
            values = {
                "title": "Chair",
                "publisher_id": publisher_id,
                "region_id": region_id,
            }
            listing_id = await connection.scalar(
                insert(Listing).values(**values).returning(Listing.id)
            )
            other_id = await connection.scalar(
                insert(Listing).values(**values).returning(Listing.id)
            )
            await connection.commit()
            await connection.run_sync(run_command, command.upgrade, "head")

            rows = {}
            for method, distance in (
                ("pickup", None),
                ("dropoff", 12.5),
                ("delivery", 25.25),
            ):
                rows[method] = (
                    (
                        await connection.execute(
                            text(
                                "INSERT INTO listing_logistics (listing_id, method, max_distance_km) "
                                "VALUES (:listing_id, :method, :distance) RETURNING *"
                            ),
                            {
                                "listing_id": listing_id,
                                "method": method,
                                "distance": distance,
                            },
                        )
                    )
                    .mappings()
                    .one()
                )
                row = rows[method]
                self.assertIsInstance(row["id"], UUID)
                self.assertEqual(row["id"].version, 4)
                self.assertEqual(row["max_distance_km"], distance)
                self.assertIsNotNone(row["created_at"].tzinfo)
                self.assertIsNotNone(row["updated_at"].tzinfo)

            valid = {
                "listing_id": other_id,
                "method": "delivery",
                "max_distance_km": 10,
            }
            invalid_values = [
                {"listing_id": listing_id, "method": "pickup", "max_distance_km": None},
                {"method": "invalid"},
                {"method": None},
                {"method": "pickup", "max_distance_km": 1},
                {"listing_id": uuid4()},
                {"listing_id": None},
            ]
            for method in ("dropoff", "delivery"):
                for distance in (
                    None,
                    0,
                    -1,
                    float("inf"),
                    float("-inf"),
                    float("nan"),
                ):
                    invalid_values.append(
                        {"method": method, "max_distance_km": distance}
                    )
            for invalid in invalid_values:
                with self.subTest(logistics=invalid), self.assertRaises(IntegrityError):
                    async with connection.begin_nested():
                        await connection.execute(
                            insert(ListingLogistics).values(**(valid | invalid))
                        )
            # A different listing can offer the same method.
            await connection.execute(
                insert(ListingLogistics).values(listing_id=other_id, method="pickup")
            )
            old_time = datetime(2000, 1, 1, tzinfo=timezone.utc)
            dropoff_id = rows["dropoff"]["id"]
            await connection.execute(
                text(
                    "UPDATE listing_logistics SET updated_at = :old_time WHERE id = :id"
                ),
                {"old_time": old_time, "id": dropoff_id},
            )
            await connection.execute(
                update(ListingLogistics)
                .where(ListingLogistics.id == dropoff_id)
                .values(max_distance_km=20.25)
            )
            self.assertGreater(
                await connection.scalar(
                    select(ListingLogistics.updated_at).where(
                        ListingLogistics.id == dropoff_id
                    )
                ),
                old_time,
            )
            await connection.execute(
                text("DELETE FROM listings WHERE id = :id"), {"id": listing_id}
            )
            self.assertIsNone(
                await connection.scalar(
                    select(ListingLogistics.id).where(
                        ListingLogistics.listing_id == listing_id
                    )
                )
            )
            self.assertIsNotNone(
                await connection.scalar(
                    select(ListingLogistics.id).where(
                        ListingLogistics.listing_id == other_id
                    )
                )
            )
            await connection.commit()

            await connection.run_sync(
                run_command, command.downgrade, "0004_create_listing_images"
            )
            self.assertIsNone(
                await connection.scalar(text("SELECT to_regclass('listing_logistics')"))
            )
            self.assertEqual(
                await connection.scalar(
                    select(Listing.id).where(Listing.id == other_id)
                ),
                other_id,
            )
            await connection.rollback()
            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)

    async def test_orm_loads_multiple_logistics_methods_and_deletes_orphans(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, "head")
        sessions = create_session_factory(self.engine)
        async with sessions() as session:
            listing = Listing(
                title="Chair",
                publisher=User(username="publisher"),
                region=Region(city="Boston", state_code="MA"),
                logistics=[
                    ListingLogistics(method="pickup"),
                    ListingLogistics(method="dropoff", max_distance_km=12.5),
                    ListingLogistics(method="delivery", max_distance_km=25.25),
                ],
            )
            session.add(listing)
            await session.commit()
            listing_id = listing.id
            for logistics in listing.logistics:
                self.assertEqual(logistics.id.version, 4)
                self.assertEqual(logistics.listing_id, listing_id)
                self.assertIs(logistics.listing, listing)

        async with sessions() as session:
            listing = await session.scalar(
                select(Listing)
                .options(selectinload(Listing.logistics))
                .where(Listing.id == listing_id)
            )
            self.assertEqual(
                {
                    logistics.method: logistics.max_distance_km
                    for logistics in listing.logistics
                },
                {"pickup": None, "dropoff": 12.5, "delivery": 25.25},
            )
            removed = listing.logistics.pop(0)
            await session.commit()
            self.assertIsNone(
                await session.scalar(
                    select(ListingLogistics.id).where(ListingLogistics.id == removed.id)
                )
            )
            self.assertEqual(len(listing.logistics), 2)
