import asyncio
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main as api
from app.api.auth import get_auth_settings
from app.auth_tokens import issue_session_token
from app.db.session import create_database_engine, database_url
from app.models.listing import Listing
from app.models.listing_logistics import ListingLogistics
from app.models.proposal import Proposal
from app.models.proposal_creation import ProposalCreation
from app.models.region import Region
from app.models.user import User
from fakes import make_settings


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1", "Requires local PostgreSQL"
)
class BuyerProposalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = "test_buyer_" + uuid4().hex
        self.admin = create_database_engine()
        self.addAsyncCleanup(self.admin.dispose)
        async with self.admin.begin() as c:
            await c.execute(CreateSchema(self.schema))
        self.addAsyncCleanup(self.drop_schema)
        self.engine = create_async_engine(
            database_url(), connect_args={"options": "-csearch_path=" + self.schema}
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as c:

            def migrate(sync):
                config = Config(
                    str(Path(__file__).resolve().parents[1] / "alembic.ini")
                )
                config.attributes["connection"] = sync
                command.upgrade(config, "head")

            await c.run_sync(migrate)
            self.seller = await c.scalar(
                insert(User).values(username="seller").returning(User.id)
            )
            self.buyer = await c.scalar(
                insert(User).values(username="buyer").returning(User.id)
            )
            self.other = await c.scalar(
                insert(User).values(username="other").returning(User.id)
            )
            region = await c.scalar(
                insert(Region)
                .values(city="Boston", state_code="MA")
                .returning(Region.id)
            )
            self.listing = await c.scalar(
                insert(Listing)
                .values(
                    title="Chair",
                    publisher_id=self.seller,
                    region_id=region,
                    quantity=3,
                )
                .returning(Listing.id)
            )
            await c.execute(
                insert(ListingLogistics).values(
                    listing_id=self.listing, method="pickup"
                )
            )
        self.enterContext(
            patch.object(api, "create_database_engine", return_value=self.engine)
        )
        await self.enterAsyncContext(api.lifespan(api.app))
        self.settings = make_settings()
        api.app.dependency_overrides[get_auth_settings] = lambda: self.settings
        self.addCleanup(api.app.dependency_overrides.clear)
        self.client = await self.enterAsyncContext(
            AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test")
        )

    async def drop_schema(self):
        async with self.admin.begin() as c:
            await c.execute(DropSchema(self.schema, cascade=True))

    def auth(self, user=None):
        return {
            "Authorization": "Bearer "
            + issue_session_token(str(user or self.buyer), self.settings)
        }

    async def create(self, key=None, user=None, **changes):
        body = {
            "listing_id": str(self.listing),
            "quantity": 2,
            "total_price": "12.00",
            "logistic_method": "pickup",
        } | changes
        return await self.client.post(
            "/proposals",
            json=body,
            headers=self.auth(user) | {"Idempotency-Key": str(key or uuid4())},
        )

    async def test_create_and_withdraw_preserves_offer_and_stock(self):
        created = await self.create()
        self.assertEqual(created.status_code, 201, created.text)
        original = created.json()
        url = "/proposals/" + original["id"] + "/withdraw"
        withdrawn = await self.client.post(url, headers=self.auth())
        self.assertEqual(withdrawn.status_code, 200, withdrawn.text)
        self.assertEqual(withdrawn.json()["status"], "withdrawn")
        self.assertEqual(withdrawn.json()["created_at"], original["created_at"])
        self.assertGreater(withdrawn.json()["updated_at"], original["updated_at"])
        self.assertEqual(
            (await self.client.post(url, headers=self.auth())).json(), withdrawn.json()
        )
        async with self.engine.connect() as c:
            self.assertEqual(await c.scalar(select(Listing.quantity)), 3)
            self.assertEqual(
                await c.scalar(select(func.count()).select_from(Proposal)), 1
            )

    async def test_concurrent_creation_retries_and_payload_conflict(self):
        key = uuid4()
        first, second = await asyncio.gather(self.create(key), self.create(key))
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json(), second.json())
        self.assertEqual((await self.create(key, total_price="13.00")).status_code, 409)
        async with self.engine.connect() as c:
            self.assertEqual(
                await c.scalar(select(func.count()).select_from(Proposal)), 1
            )

    async def test_invalid_creation_rolls_back_key_and_valid_retry_succeeds(self):
        key = uuid4()
        self.assertEqual((await self.create(key, quantity=4)).status_code, 409)
        async with self.engine.connect() as c:
            self.assertEqual(
                await c.scalar(select(func.count()).select_from(ProposalCreation)), 0
            )
        self.assertEqual((await self.create(key)).status_code, 201)
        self.assertEqual(
            (await self.create(logistic_method="delivery")).status_code, 422
        )
        self.assertEqual((await self.create(user=self.seller)).status_code, 403)

    async def test_one_pending_proposal_per_buyer_and_listing(self):
        # Separate submissions, so the idempotency key does not merge them.
        responses = await asyncio.gather(self.create(), self.create())
        self.assertEqual(sorted(r.status_code for r in responses), [201, 409])
        created, refused = sorted(responses, key=lambda r: r.status_code)
        self.assertIn("already have a pending proposal", refused.json()["detail"])
        self.assertEqual((await self.create(user=self.other)).status_code, 201)

        url = "/proposals/" + created.json()["id"] + "/withdraw"
        self.assertEqual(
            (await self.client.post(url, headers=self.auth())).status_code, 200
        )
        self.assertEqual((await self.create()).status_code, 201)

        for status in ("accepted", "rejected", "outofstock"):
            with self.subTest(status=status):
                async with self.engine.begin() as c:
                    await c.execute(update(Proposal).values(status=status))
                self.assertEqual((await self.create()).status_code, 201)

    async def test_pending_proposal_does_not_block_another_listing(self):
        self.assertEqual((await self.create()).status_code, 201)
        async with self.engine.begin() as c:
            lamp = await c.scalar(
                insert(Listing)
                .values(
                    title="Lamp",
                    publisher_id=self.seller,
                    region_id=await c.scalar(select(Region.id)),
                    quantity=3,
                )
                .returning(Listing.id)
            )
            await c.execute(
                insert(ListingLogistics).values(listing_id=lamp, method="pickup")
            )
        self.assertEqual((await self.create(listing_id=str(lamp))).status_code, 201)

    async def test_permissions_and_terminal_status(self):
        created = (await self.create()).json()
        url = "/proposals/" + created["id"] + "/withdraw"
        self.assertEqual((await self.client.post(url)).status_code, 401)
        self.assertEqual(
            (await self.client.post(url, headers=self.auth(self.other))).status_code,
            404,
        )
        for status in ("accepted", "rejected", "outofstock"):
            async with self.engine.begin() as c:
                await c.execute(update(Proposal).values(status=status))
            self.assertEqual(
                (await self.client.post(url, headers=self.auth())).status_code, 409
            )

    async def test_input_validation_and_banned_buyer(self):
        for changes in (
            {"quantity": 0},
            {"quantity": True},
            {"total_price": "NaN"},
            {"total_price": "1.234"},
            {"buyer_id": str(self.other)},
            {"comment": "x" * 1001},
        ):
            self.assertEqual((await self.create(**changes)).status_code, 422)
        async with self.engine.begin() as c:
            await c.execute(
                update(User).where(User.id == self.buyer).values(status="banned")
            )
        self.assertEqual((await self.create()).status_code, 403)
