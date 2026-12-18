import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main as api
from app.api.auth import get_auth_settings
from app.auth_tokens import GoogleProfile
from app.db.session import (
    create_database_engine,
    create_session_factory,
    database_url,
)
from app.models.seed_credential import SeedCredential
from app.models.user import User
from app.repositories.users import find_seed_user, find_user, sign_in_user
from fakes import make_settings
from seeds.users import read_users, seed_users

BACKEND_DIR = Path(__file__).resolve().parents[1]


def google_profile(sub="google-1", email="alice.smith@nyu.edu") -> GoogleProfile:
    return GoogleProfile(sub=sub, email=email, name="Alice Smith", picture=None)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test sign-in against PostgreSQL",
)
class UsersDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = "test_users_api_" + uuid4().hex
        self.admin = create_database_engine()
        self.addAsyncCleanup(self.admin.dispose)
        async with self.admin.begin() as connection:
            await connection.execute(CreateSchema(self.schema))
        self.addAsyncCleanup(self.drop_schema)
        self.engine = create_async_engine(
            database_url(), connect_args={"options": f"-csearch_path={self.schema}"}
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.connect() as connection:

            def upgrade(sync_connection):
                config = Config(str(BACKEND_DIR / "alembic.ini"))
                config.attributes["connection"] = sync_connection
                command.upgrade(config, "head")

            await connection.run_sync(upgrade)
        self.sessions = create_session_factory(self.engine)

    async def drop_schema(self):
        async with self.admin.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def test_first_sign_in_creates_the_user_and_the_next_one_finds_it(self):
        async with self.sessions() as session:
            user, is_new_user = await sign_in_user(session, google_profile())
        self.assertTrue(is_new_user)
        self.assertEqual(user.id.version, 4)
        self.assertEqual(user.username, "alice_smith")
        self.assertEqual(user.email, "alice.smith@nyu.edu")
        self.assertEqual(user.status, "active")
        self.assertTrue(user.edu_verified)
        self.assertIsNotNone(user.created_at)
        self.assertIsNotNone(user.last_login_at)

        # The same Google account signs in again with a changed name.
        changed = GoogleProfile(
            sub="google-1",
            email="alice.smith@nyu.edu",
            name="Alice S.",
            picture="https://example.com/alice.png",
        )
        async with self.sessions() as session:
            again, is_new_user = await sign_in_user(session, changed)
        self.assertFalse(is_new_user)
        self.assertEqual(again.id, user.id)
        self.assertEqual(again.username, "alice_smith")
        self.assertEqual(again.name, "Alice S.")
        self.assertEqual(again.avatar_url, "https://example.com/alice.png")

        async with self.sessions() as session:
            self.assertEqual(await session.scalar(select(func.count(User.id))), 1)
            found = await find_user(session, user.id)
            self.assertEqual(found.name, "Alice S.")
            self.assertIsNone(await find_user(session, uuid4()))

    async def test_taken_usernames_get_a_number(self):
        async with self.sessions() as session:
            session.add(User(username="alice_smith"))
            await session.commit()
        async with self.sessions() as session:
            second, _ = await sign_in_user(session, google_profile(sub="google-2"))
        async with self.sessions() as session:
            third, _ = await sign_in_user(
                session, google_profile(sub="google-3", email="Alice.Smith@gmail.com")
            )
        self.assertEqual(second.username, "alice_smith_2")
        self.assertEqual(third.username, "alice_smith_3")
        self.assertTrue(second.edu_verified)
        self.assertFalse(third.edu_verified)

    async def test_seed_passcodes_rotate_and_database_edits_take_effect(self):
        fixtures = read_users(BACKEND_DIR / "seeds/data/users")
        with patch("seeds.users.secrets.choice", return_value="a"):
            await seed_users(self.engine, fixtures)
        fixture = fixtures[0].data
        async with self.sessions() as session:
            codes = (await session.scalars(select(SeedCredential))).all()
            self.assertEqual(len(codes), len(fixtures))
            self.assertTrue(all(code.passcode == "aaaaaa" for code in codes))
            user = await find_seed_user(session, fixture.username, "aaaaaa")
            self.assertEqual(user.id, fixture.id)
            self.assertIsNone(user.google_sub)
            self.assertIsNone(user.email)
            self.assertIsNone(await find_seed_user(session, fixture.username, "AAAAAA"))
            self.assertIsNone(await find_seed_user(session, "missing", "aaaaaa"))

        # A regular Google user has no entry in the passcode table.
        async with self.sessions() as session:
            regular, _ = await sign_in_user(session, google_profile())
            self.assertIsNone(await find_seed_user(session, regular.username, "aaaaaa"))

        async with self.engine.begin() as connection:
            await connection.execute(
                update(SeedCredential)
                .where(SeedCredential.user_id == fixture.id)
                .values(passcode="manual-edit")
            )
        async with self.sessions() as session:
            self.assertIsNone(await find_seed_user(session, fixture.username, "aaaaaa"))
            self.assertIsNotNone(
                await find_seed_user(session, fixture.username, "manual-edit")
            )

        with patch("seeds.users.secrets.choice", return_value="b"):
            await seed_users(self.engine, [fixtures[0]])
        async with self.sessions() as session:
            self.assertIsNone(
                await find_seed_user(session, fixture.username, "manual-edit")
            )
            self.assertEqual(
                (await find_seed_user(session, fixture.username, "bbbbbb")).id,
                fixture.id,
            )
            other = fixtures[1].data
            self.assertIsNotNone(
                await find_seed_user(session, other.username, "aaaaaa")
            )
            self.assertEqual(await session.scalar(select(func.count(User.id))), 7)

        # Deleting a seed user removes their credential without leaving an orphan.
        async with self.engine.begin() as connection:
            await connection.execute(delete(User).where(User.id == fixture.id))
        async with self.sessions() as session:
            self.assertIsNone(await session.get(SeedCredential, fixture.id))

    async def test_seed_login_api_preserves_seeded_identity_and_profile(self):
        fixtures = read_users(BACKEND_DIR / "seeds/data/users")
        await seed_users(self.engine, fixtures)
        fixture = fixtures[0].data
        async with self.sessions() as session:
            passcode = (await session.get(SeedCredential, fixture.id)).passcode
        self.assertRegex(passcode, r"^[a-z]{6}$")
        self.enterContext(
            patch.object(api, "create_database_engine", return_value=self.engine)
        )
        api.app.dependency_overrides[get_auth_settings] = lambda: make_settings(
            seed_login_enabled=True, google_client_id=None
        )
        self.addCleanup(api.app.dependency_overrides.clear)
        await self.enterAsyncContext(api.lifespan(api.app))
        client = await self.enterAsyncContext(
            AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test")
        )
        response = await client.post(
            "/auth/seed-login",
            json={"username": fixture.username, "passcode": passcode},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["user"]["id"], str(fixture.id))
        self.assertEqual(body["user"]["username"], fixture.username)
        self.assertEqual(body["user"]["email"], "")
        self.assertFalse(body["is_new_user"])
        self.assertNotIn("passcode", response.text)
        me = await client.get(
            "/users/me", headers={"Authorization": f"Bearer {body['access_token']}"}
        )
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["id"], str(fixture.id))
        async with self.sessions() as session:
            user = await session.get(User, fixture.id)
            self.assertIsNotNone(user.last_login_at)
            self.assertIsNone(user.google_sub)
            self.assertEqual(await session.scalar(select(func.count(User.id))), 6)

    async def test_dev_sign_in_then_me_through_the_api(self):
        self.enterContext(
            patch.object(api, "create_database_engine", return_value=self.engine)
        )
        api.app.dependency_overrides[get_auth_settings] = lambda: make_settings(
            dev_login_enabled=True
        )
        self.addCleanup(api.app.dependency_overrides.clear)
        await self.enterAsyncContext(api.lifespan(api.app))
        client = await self.enterAsyncContext(
            AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test")
        )

        self.assertEqual((await client.get("/users/me")).status_code, 401)
        signed_in = await client.post(
            "/auth/dev-login", json={"email": "student@nyu.edu", "name": "Shawn"}
        )
        self.assertEqual(signed_in.status_code, 200)
        body = signed_in.json()
        self.assertTrue(body["is_new_user"])
        self.assertEqual(body["user"]["username"], "student")

        token = body["access_token"]
        me = await client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["id"], body["user"]["id"])
        self.assertEqual(me.json()["name"], "Shawn")

        # A ban takes effect on the very next request.
        async with self.engine.begin() as connection:
            await connection.execute(update(User).values(status="banned"))
        banned = await client.get(
            "/users/me", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(banned.status_code, 403)
