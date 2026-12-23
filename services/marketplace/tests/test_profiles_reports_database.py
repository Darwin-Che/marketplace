import asyncio
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main as api
from app.api.auth import get_auth_settings
from app.db.session import create_database_engine, database_url
from app.models.chat import Conversation, ConversationParticipant
from app.models.listing import Listing
from app.models.region import Region
from app.models.report import Report
from app.models.seed_credential import SeedCredential
from app.models.user import User
from app.repositories.conversations import create_conversation
from fakes import make_settings
from seeds.listings import read_listings, seed_listings
from seeds.users import read_users, seed_users

BACKEND_DIR = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test profiles and reports against PostgreSQL",
)
class ProfilesAndReportsDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Same setup as tests/test_listings_database.py: migrate a private
        # schema, then load the demo users, regions and listings.
        self.schema = "test_profiles_reports_" + uuid4().hex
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
        self.fixtures = read_listings(BACKEND_DIR / "seeds/data/listings")
        await seed_users(self.engine, read_users(BACKEND_DIR / "seeds/data/users"))
        keys = {
            (
                item.data.region.state_code,
                item.data.region.city,
                item.data.region.postal_code,
            )
            for item in self.fixtures
        }
        async with self.engine.begin() as connection:
            await connection.execute(
                insert(Region),
                [
                    {"state_code": state, "city": city, "postal_code": postal}
                    for state, city, postal in keys
                ],
            )
        await seed_listings(self.engine, self.fixtures)

        self.enterContext(
            patch.object(api, "create_database_engine", return_value=self.engine)
        )
        api.app.dependency_overrides[get_auth_settings] = lambda: make_settings(
            dev_login_enabled=True
        )
        self.addCleanup(api.app.dependency_overrides.clear)
        await self.enterAsyncContext(api.lifespan(api.app))
        self.client = await self.enterAsyncContext(
            AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test")
        )

    async def drop_schema(self):
        async with self.admin.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def sign_in(self, email="student@nyu.edu") -> str:
        response = await self.client.post("/auth/dev-login", json={"email": email})
        self.assertEqual(response.status_code, 200)
        return response.json()["user"]["id"]

    async def report_count(self) -> int:
        async with self.engine.connect() as connection:
            return await connection.scalar(select(func.count(Report.id)))

    async def test_chat_center_privacy_sorting_and_read_marks(self):
        self.assertEqual((await self.client.get("/conversations")).status_code, 401)
        buyer = await self.sign_in()
        self.assertEqual((await self.client.get("/conversations")).json(), [])
        listing = self.fixtures[0].data
        other = next(
            item.data
            for item in self.fixtures
            if item.data.publisher_id != listing.publisher_id
        )

        async def start(item):
            return (
                await self.client.post(
                    "/conversations", json={"listing_id": str(item.id)}
                )
            ).json()["id"]

        first, second = await start(listing), await start(other)
        empty = (await self.client.get("/conversations")).json()
        self.assertEqual([item["id"] for item in empty], [second, first])
        self.assertIsNone(empty[0]["latest_message"])
        self.assertEqual(empty[0]["listing"]["id"], str(other.id))
        self.assertEqual(empty[0]["listing"]["title"], other.title)
        self.assertFalse(empty[0]["has_unread"])
        payload = {"body": "Hello seller", "client_idem_id": str(uuid4())}
        message = (
            await self.client.post(f"/conversations/{first}/send", json=payload)
        ).json()
        rows = (await self.client.get("/conversations")).json()
        self.assertEqual([item["id"] for item in rows], [first, second])
        self.assertEqual(rows[0]["latest_message"], message)
        self.assertEqual(rows[0]["last_activity_at"], message["sent_at"])
        self.assertFalse(rows[0]["has_unread"])
        self.assertEqual(rows[0]["other_user"]["id"], str(listing.publisher_id))
        self.assertNotIn("email", rows[0]["other_user"])
        self.assertEqual(rows[0]["read_mark_seq"], 0)

        # Log in as the seeded seller using the existing local test login.
        async with self.engine.connect() as connection:
            username, passcode = (
                await connection.execute(
                    select(User.username, SeedCredential.passcode)
                    .join(SeedCredential)
                    .where(User.id == listing.publisher_id)
                )
            ).one()
        api.app.dependency_overrides[get_auth_settings] = lambda: make_settings(
            dev_login_enabled=True, seed_login_enabled=True
        )
        self.client.cookies.clear()
        self.assertEqual(
            (
                await self.client.post(
                    "/auth/seed-login",
                    json={"username": username, "passcode": passcode},
                )
            ).status_code,
            200,
        )
        seller_rows = (await self.client.get("/conversations")).json()
        self.assertEqual(len(seller_rows), 1)
        self.assertEqual(seller_rows[0]["other_user"]["id"], buyer)
        self.assertTrue(seller_rows[0]["has_unread"])
        self.assertEqual(seller_rows[0]["listing"]["id"], str(listing.id))
        read_path = f"/conversations/{first}/read"
        self.assertEqual(
            (await self.client.post(read_path, json={"seq": 1})).status_code, 204
        )
        await self.client.post(read_path, json={"seq": 0})
        row = (await self.client.get("/conversations")).json()[0]
        self.assertEqual(row["read_mark_seq"], 1)
        self.assertFalse(row["has_unread"])
        self.assertEqual(
            (await self.client.post(read_path, json={"seq": 999})).status_code, 422
        )
        reply = await self.client.post(
            f"/conversations/{first}/send",
            json={"body": "Yes, available", "client_idem_id": str(uuid4())},
        )
        self.assertEqual(reply.status_code, 201)
        self.client.cookies.clear()
        await self.sign_in()
        self.assertTrue(
            (await self.client.get("/conversations")).json()[0]["has_unread"]
        )
        self.client.cookies.clear()
        await self.sign_in("outsider@example.com")
        self.assertEqual((await self.client.get("/conversations")).json(), [])
        self.assertEqual(
            (await self.client.post(read_path, json={"seq": 1})).status_code, 404
        )

    async def test_messages_are_private_ordered_and_retry_safe(self):
        listing = self.fixtures[0].data
        buyer = await self.sign_in()
        conversation = (
            await self.client.post(
                "/conversations", json={"listing_id": str(listing.id)}
            )
        ).json()["id"]
        path = f"/conversations/{conversation}/messages"
        send_path = f"/conversations/{conversation}/send"
        body = {"body": " Is this available? ", "client_idem_id": str(uuid4())}
        first = await self.client.post(send_path, json=body)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["body"], "Is this available?")
        self.assertEqual(first.json()["sender_id"], buyer)
        self.assertEqual(
            set(first.json()),
            {
                "id",
                "conversation_id",
                "seq",
                "sender_id",
                "body",
                "sent_at",
                "client_idem_id",
            },
        )
        self.assertEqual(first.json()["conversation_id"], conversation)
        self.assertEqual(first.json()["client_idem_id"], body["client_idem_id"])
        again = await self.client.post(send_path, json=body)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["id"], first.json()["id"])
        self.assertEqual(
            (
                await self.client.post(send_path, json=body | {"body": "Changed"})
            ).status_code,
            409,
        )
        self.assertEqual(
            (await self.client.post(send_path, json=body | {"body": "  "})).status_code,
            422,
        )
        second = await self.client.post(
            send_path,
            json={"body": "When can I pick it up?", "client_idem_id": str(uuid4())},
        )
        self.assertEqual(second.json()["seq"], 2)
        self.assertEqual(len((await self.client.get(path)).json()), 2)
        self.assertEqual(
            [m["seq"] for m in (await self.client.get(path + "?limit=1")).json()], [2]
        )
        self.assertEqual(
            [
                m["seq"]
                for m in (await self.client.get(path + "?before_seq=2&limit=1")).json()
            ],
            [1],
        )
        self.assertEqual(
            [
                m["seq"]
                for m in (await self.client.get(path + "?after_seq=0&limit=1")).json()
            ],
            [1],
        )
        self.assertEqual((await self.client.get(path + "?before_seq=1")).json(), [])
        self.assertEqual((await self.client.get(path + "?after_seq=2")).json(), [])
        for query in (
            "limit=0",
            "limit=101",
            "before_seq=0",
            "after_seq=-1",
            "before_seq=3&after_seq=0",
        ):
            self.assertEqual(
                (await self.client.get(path + "?" + query)).status_code, 422
            )

        self.assertEqual(len((await self.client.get(path + "?after_seq=1")).json()), 1)
        self.client.cookies.clear()
        self.assertEqual((await self.client.get(path)).status_code, 401)
        await self.sign_in("outsider@example.com")
        self.assertEqual((await self.client.get(path)).status_code, 404)
        self.assertEqual(
            (await self.client.post(send_path, json=body)).status_code, 404
        )

    async def test_conversation_creation_reuse_and_concurrency(self):
        listing = self.fixtures[0].data
        buyer = UUID(await self.sign_in())
        body = {"listing_id": str(listing.id)}
        first = await self.client.post("/conversations", json=body)
        self.assertEqual(first.status_code, 201)
        second = await self.client.post("/conversations", json=body)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()["id"], second.json()["id"])
        other = next(
            item.data
            for item in self.fixtures
            if item.data.publisher_id == listing.publisher_id
            and item.data.id != listing.id
        )
        reused = await self.client.post(
            "/conversations", json={"listing_id": str(other.id)}
        )
        self.assertEqual(reused.json()["id"], first.json()["id"])
        card = (await self.client.get("/conversations")).json()[0]["listing"]
        self.assertEqual(card["id"], str(other.id))
        self.assertEqual(card["title"], other.title)

        # Race independent transactions for a new pair, including reverse order.
        seller = next(
            item.data.publisher_id
            for item in self.fixtures
            if item.data.publisher_id != listing.publisher_id
        )
        sessions = async_sessionmaker(self.engine)

        async def create(left, right):
            async with sessions() as session:
                return await create_conversation(session, left, right)

        results = await asyncio.gather(
            create(buyer, seller), create(seller, buyer), create(buyer, seller)
        )
        self.assertEqual(len({result[0] for result in results}), 1)
        self.assertEqual(sum(result[1] for result in results), 1)
        async with self.engine.connect() as connection:
            self.assertEqual(
                await connection.scalar(select(func.count(Conversation.id))), 2
            )
            participants = (
                (
                    await connection.execute(
                        select(ConversationParticipant.user_id).where(
                            ConversationParticipant.conversation_id
                            == UUID(first.json()["id"])
                        )
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(set(participants), {buyer, listing.publisher_id})

        for status in ("hidden", "sold", "archived"):
            async with self.engine.begin() as connection:
                await connection.execute(
                    update(Listing)
                    .where(Listing.id == listing.id)
                    .values(status=status)
                )
            self.assertEqual(
                (await self.client.post("/conversations", json=body)).status_code, 404
            )

    async def test_seeded_publisher_profile_and_listings(self):
        listing = self.fixtures[0].data
        publisher_id = str(listing.publisher_id)
        theirs = [
            item.data
            for item in self.fixtures
            if item.data.publisher_id == listing.publisher_id
        ]

        profile = (await self.client.get("/users/" + publisher_id)).json()
        self.assertEqual(profile["id"], publisher_id)
        # Seeded users have no Google name, so the username is shown.
        self.assertEqual(profile["name"], profile["username"])
        self.assertFalse(profile["edu_verified"])
        self.assertNotIn("email", profile)

        first = (
            await self.client.get(f"/users/{publisher_id}/listings?limit=4")
        ).json()
        second = (
            await self.client.get(f"/users/{publisher_id}/listings?limit=4&offset=4")
        ).json()
        self.assertEqual(
            (first["total"], first["limit"], first["offset"]), (len(theirs), 4, 0)
        )
        items = first["items"] + second["items"]
        self.assertEqual(
            {item["id"] for item in items}, {str(item.id) for item in theirs}
        )
        self.assertEqual({item["publisher"]["id"] for item in items}, {publisher_id})
        keys = [(item["created_at"], item["id"]) for item in items]
        self.assertEqual(keys, sorted(keys, reverse=True))

        # Hidden listings leave the public list and the total.
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Listing).where(Listing.id == listing.id).values(status="hidden")
            )
        page = (await self.client.get(f"/users/{publisher_id}/listings")).json()
        self.assertEqual(page["total"], len(theirs) - 1)
        self.assertNotIn(str(listing.id), {item["id"] for item in page["items"]})

    async def test_signed_in_user_profile_and_missing_or_banned_users(self):
        user_id = await self.sign_in()
        profile = (await self.client.get("/users/" + user_id)).json()
        self.assertEqual(profile["username"], "student")
        self.assertTrue(profile["edu_verified"])
        self.assertNotIn("email", profile)
        page = (await self.client.get(f"/users/{user_id}/listings")).json()
        self.assertEqual((page["items"], page["total"]), ([], 0))

        async with self.engine.begin() as connection:
            await connection.execute(
                update(User).where(User.username == "student").values(status="banned")
            )
        for target in (user_id, str(uuid4()), "does-not-exist"):
            with self.subTest(target=target):
                self.assertEqual(
                    (await self.client.get("/users/" + target)).status_code, 404
                )
                self.assertEqual(
                    (await self.client.get(f"/users/{target}/listings")).status_code,
                    404,
                )

    async def test_banned_sellers_listings_are_hidden_until_the_ban_is_lifted(self):
        listing = self.fixtures[0].data
        theirs = {
            str(item.data.id)
            for item in self.fixtures
            if item.data.publisher_id == listing.publisher_id
        }
        await self.sign_in()

        async def set_status(status):
            async with self.engine.begin() as connection:
                await connection.execute(
                    update(User)
                    .where(User.id == listing.publisher_id)
                    .values(status=status)
                )

        async def public_listings():
            return (await self.client.get("/listings?limit=100")).json()

        before = await public_listings()
        self.assertLessEqual(theirs, {item["id"] for item in before["items"]})

        await set_status("banned")
        page = await public_listings()
        self.assertTrue(theirs.isdisjoint(item["id"] for item in page["items"]))
        self.assertEqual(page["total"], before["total"] - len(theirs))
        detail = await self.client.get(f"/listings/{listing.id}")
        self.assertEqual(detail.status_code, 404)
        report = await self.client.post(
            "/reports", json={"listing_id": str(listing.id), "reason": "scam"}
        )
        self.assertEqual(report.status_code, 404)
        conversation = await self.client.post(
            "/conversations", json={"listing_id": str(listing.id)}
        )
        self.assertEqual(conversation.status_code, 404)

        await set_status("active")
        self.assertEqual(await public_listings(), before)

    async def test_report_once_then_conflict_and_other_rejections(self):
        listing = self.fixtures[0].data
        body = {"listing_id": str(listing.id), "reason": "scam", "note": " Fake. "}

        self.assertEqual(
            (await self.client.post("/reports", json=body)).status_code, 401
        )
        user_id = await self.sign_in()

        created = await self.client.post("/reports", json=body)
        self.assertEqual(created.status_code, 201)
        report = created.json()
        self.assertEqual(report["listing_id"], str(listing.id))
        self.assertEqual((report["note"], report["status"]), ("Fake.", "open"))

        again = await self.client.post("/reports", json=body | {"reason": "other"})
        self.assertEqual(again.status_code, 409)
        self.assertEqual(await self.report_count(), 1)

        # A rejected report does not get in the way of the next one.
        other = self.fixtures[1].data
        second = await self.client.post(
            "/reports", json={"listing_id": str(other.id), "reason": "other"}
        )
        self.assertEqual(second.status_code, 201)
        self.assertIsNone(second.json()["note"])

        for listing_id in (str(uuid4()), "chair"):
            with self.subTest(listing_id=listing_id):
                missing = await self.client.post(
                    "/reports", json={"listing_id": listing_id, "reason": "scam"}
                )
                self.assertEqual(missing.status_code, 404)

        # Nobody can report their own listing.
        mine = self.fixtures[2].data
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Listing)
                .where(Listing.id == mine.id)
                .values(publisher_id=UUID(user_id))
            )
        own = await self.client.post(
            "/reports", json={"listing_id": str(mine.id), "reason": "scam"}
        )
        self.assertEqual(own.status_code, 400)
        self.assertEqual(await self.report_count(), 2)

        # A second account may report the same listing.
        self.client.cookies.clear()
        await self.sign_in("someone@gmail.com")
        self.assertEqual(
            (await self.client.post("/reports", json=body)).status_code, 201
        )
        self.assertEqual(await self.report_count(), 3)
