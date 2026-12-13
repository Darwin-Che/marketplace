import os
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import create_database_engine, database_url

CONFIG_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"
BEFORE = "0006_regions_unique_location"
SIGN_IN = "0007_users_sign_in"


def run_command(connection, operation, *args):
    config = Config(str(CONFIG_PATH))
    config.attributes["connection"] = connection
    operation(config, *args)


class UsersSignInMigrationSQLTests(unittest.TestCase):
    def test_upgrade_adds_sign_in_columns_without_database_access(self):
        output = StringIO()
        config = Config(str(CONFIG_PATH), output_buffer=output)
        with (
            patch.dict(os.environ, {"PGPASSWORD": "offline-only"}),
            redirect_stderr(StringIO()),
        ):
            command.upgrade(config, f"{BEFORE}:{SIGN_IN}", sql=True)
        sql = output.getvalue()
        for column in (
            "google_sub",
            "email",
            "name",
            "avatar_url",
            "status",
            "edu_verified",
            "last_login_at",
        ):
            self.assertIn(f"ALTER TABLE users ADD COLUMN {column} ", sql)
        self.assertIn("uq_users_google_sub", sql)
        self.assertIn("ck_users_status", sql)
        self.assertIn("ix_users_email", sql)
        self.assertIn(SIGN_IN, sql)
        self.assertNotIn("CREATE TABLE users", sql)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test the sign-in migration against PostgreSQL",
)
class UsersSignInMigrationDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # All DDL and test rows are confined to this uniquely named schema.
        self.schema = "test_users_sign_in_" + uuid4().hex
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

    async def user_columns(self, connection) -> set[str]:
        rows = await connection.scalars(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = :schema AND table_name = 'users'"
            ),
            {"schema": self.schema},
        )
        return set(rows.all())

    async def test_existing_users_keep_working_and_constraints_hold(self):
        async with self.engine.connect() as connection:
            await connection.run_sync(run_command, command.upgrade, BEFORE)
            await connection.execute(
                text("INSERT INTO users (username) VALUES ('emma'), ('daniel')")
            )
            await connection.commit()

            await connection.run_sync(run_command, command.upgrade, "head")
            await connection.run_sync(run_command, command.check)

            # A user created before sign-in existed gets the database defaults.
            emma = (
                (
                    await connection.execute(
                        text("SELECT * FROM users WHERE username = 'emma'")
                    )
                )
                .mappings()
                .one()
            )
            self.assertEqual(emma["status"], "active")
            self.assertIs(emma["edu_verified"], False)
            for column in (
                "google_sub",
                "email",
                "name",
                "avatar_url",
                "last_login_at",
            ):
                self.assertIsNone(emma[column])

            # Many users may have no Google ID, but two cannot share one.
            await connection.execute(
                text("UPDATE users SET google_sub = 'g-1' WHERE username = 'emma'")
            )
            await connection.commit()
            with self.assertRaises(IntegrityError):
                await connection.execute(
                    text(
                        "UPDATE users SET google_sub = 'g-1' WHERE username = 'daniel'"
                    )
                )
            await connection.rollback()

            with self.assertRaises(IntegrityError):
                await connection.execute(
                    text("UPDATE users SET status = 'deleted' WHERE username = 'emma'")
                )
            await connection.rollback()

            await connection.run_sync(run_command, command.downgrade, BEFORE)
            self.assertEqual(
                await self.user_columns(connection),
                {"id", "username", "created_at", "updated_at"},
            )
            self.assertEqual(
                await connection.scalar(text("SELECT count(*) FROM users")), 2
            )
            await connection.rollback()

            await connection.run_sync(run_command, command.upgrade, "head")
            self.assertIn("google_sub", await self.user_columns(connection))
