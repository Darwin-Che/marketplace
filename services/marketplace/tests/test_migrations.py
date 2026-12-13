import os
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from database import create_database_engine, database_url
from listing_orm import Listing

CONFIG_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"


def run_command(connection, operation, *args):
    config = Config(str(CONFIG_PATH))
    config.attributes["connection"] = connection
    operation(config, *args)


class MigrationSQLTests(unittest.TestCase):
    def test_initial_upgrade_generates_sql_without_database_access(self):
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
        self.assertIn("0001_create_listings", sql)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test migrations against PostgreSQL",
)
class MigrationDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_migration_upgrade_constraints_downgrade_and_reapply(self):
        # All DDL and test rows are confined to this uniquely named schema.
        schema = "test_migrations_" + uuid4().hex
        admin = create_database_engine()
        engine = None
        created = False
        try:
            async with admin.begin() as connection:
                await connection.execute(CreateSchema(schema))
            created = True
            engine = create_async_engine(
                database_url(),
                connect_args={
                    "connect_timeout": 5,
                    "options": f"-csearch_path={schema}",
                },
            )
            async with engine.connect() as connection:
                await connection.run_sync(run_command, command.upgrade, "head")
                await connection.run_sync(run_command, command.upgrade, "head")
                await connection.run_sync(run_command, command.check)

                values = {
                    "id": "example",
                    "title": "Example listing",
                    "publisher_id": "publisher",
                    "region_id": "region",
                }
                row = (
                    (
                        await connection.execute(
                            insert(Listing)
                            .values(**values)
                            .returning(Listing.__table__)
                        )
                    )
                    .mappings()
                    .one()
                )
                self.assertEqual(row["price"], Decimal("0.00"))
                self.assertEqual(row["quantity"], 1)
                self.assertEqual(row["status"], "available")
                self.assertIsNone(row["description"])
                self.assertIsNotNone(row["created_at"].tzinfo)
                await connection.commit()

                for invalid in (
                    {"price": -1},
                    {"quantity": 0},
                    {"status": "invalid"},
                    {"title": None},
                ):
                    with (
                        self.subTest(invalid=invalid),
                        self.assertRaises(IntegrityError),
                    ):
                        async with connection.begin_nested():
                            await connection.execute(
                                insert(Listing).values(
                                    **(values | {"id": "invalid"} | invalid)
                                )
                            )
                await connection.rollback()

                for status in ("available", "hidden", "sold", "archived"):
                    async with connection.begin_nested():
                        await connection.execute(
                            insert(Listing).values(
                                **(
                                    values
                                    | {
                                        "id": status,
                                        "status": status,
                                        "price": Decimal("12.34"),
                                    }
                                )
                            )
                        )
                old_time = datetime(2000, 1, 1, tzinfo=timezone.utc)
                await connection.execute(
                    text(
                        "UPDATE listings SET updated_at = :old_time WHERE id = 'example'"
                    ),
                    {"old_time": old_time},
                )
                await connection.execute(
                    update(Listing)
                    .where(Listing.id == "example")
                    .values(title="Updated title")
                )
                timestamp = await connection.scalar(
                    select(Listing.updated_at).where(Listing.id == "example")
                )
                self.assertGreater(timestamp, old_time)
                self.assertEqual(
                    await connection.scalar(
                        select(Listing.price).where(Listing.id == "sold")
                    ),
                    Decimal("12.34"),
                )
                await connection.commit()

                await connection.run_sync(run_command, command.downgrade, "base")
                self.assertIsNone(
                    await connection.scalar(text("SELECT to_regclass('listings')"))
                )
                await connection.rollback()
                await connection.run_sync(run_command, command.upgrade, "head")
                revision = await connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
                self.assertEqual(revision, "0001_create_listings")
        finally:
            if engine is not None:
                await engine.dispose()
            try:
                if created:
                    async with admin.begin() as connection:
                        await connection.execute(DropSchema(schema, cascade=True))
            finally:
                await admin.dispose()
