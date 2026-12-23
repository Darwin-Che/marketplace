"""GET /proposals?listing={id}: who sees which proposals, and in what order."""

import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main as api
from app.api.auth import get_auth_settings
from app.auth_tokens import issue_session_token
from app.db.session import create_database_engine, database_url
from app.models.listing import Listing
from app.models.proposal import Proposal
from app.models.region import Region
from app.models.user import User
from fakes import make_settings

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test proposal lists against PostgreSQL",
)
class ListingProposalsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = "test_listing_proposals_" + uuid4().hex
        self.admin = create_database_engine()
        self.addAsyncCleanup(self.admin.dispose)
        async with self.admin.begin() as connection:
            await connection.execute(CreateSchema(self.schema))
        self.addAsyncCleanup(self.drop_schema)
        self.engine = create_async_engine(
            database_url(), connect_args={"options": f"-csearch_path={self.schema}"}
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:

            def migrate(sync_connection):
                config = Config(
                    str(Path(__file__).resolve().parents[1] / "alembic.ini")
                )
                config.attributes["connection"] = sync_connection
                command.upgrade(config, "head")

            await connection.run_sync(migrate)
            self.seller = await self.add_user(connection, "seller")
            self.buyer = await self.add_user(
                connection, "buyer", name="Bea Buyer", email="bea@example.com"
            )
            self.other = await self.add_user(connection, "other")
            region = await connection.scalar(
                insert(Region)
                .values(city="Boston", state_code="MA")
                .returning(Region.id)
            )
            self.listing, self.second_listing = [
                await connection.scalar(
                    insert(Listing)
                    .values(
                        title=title,
                        publisher_id=self.seller,
                        region_id=region,
                        quantity=3,
                    )
                    .returning(Listing.id)
                )
                for title in ("Chair", "Lamp")
            ]
            # The oldest offer changed last, so creation order would be wrong.
            self.withdrawn = await self.add_proposal(
                connection, self.buyer, created=0, updated=30, status="withdrawn"
            )
            self.others = await self.add_proposal(
                connection, self.other, created=10, updated=10
            )
            self.pending = await self.add_proposal(
                connection, self.buyer, created=20, updated=20, comment="Hello"
            )
            await self.add_proposal(
                connection,
                self.buyer,
                created=40,
                updated=40,
                listing_id=self.second_listing,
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
        async with self.admin.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def add_user(self, connection, username, **values) -> UUID:
        return await connection.scalar(
            insert(User).values(username=username, **values).returning(User.id)
        )

    async def add_proposal(
        self, connection, buyer_id, created, updated, **values
    ) -> str:
        proposal_id = await connection.scalar(
            insert(Proposal)
            .values(
                {
                    "listing_id": self.listing,
                    "buyer_id": buyer_id,
                    "quantity": 1,
                    "total_price": "12.50",
                    "logistic_method": "pickup",
                    "created_at": START + timedelta(minutes=created),
                    "updated_at": START + timedelta(minutes=updated),
                }
                | values
            )
            .returning(Proposal.id)
        )
        return str(proposal_id)

    async def get(self, user=None, listing=None, **params):
        headers = {}
        if user:
            token = issue_session_token(str(user), self.settings)
            headers["Authorization"] = f"Bearer {token}"
        return await self.client.get(
            "/proposals",
            params={"listing": str(listing or self.listing)} | params,
            headers=headers,
        )

    async def ids(self, user, **params) -> list[str]:
        response = await self.get(user, **params)
        self.assertEqual(response.status_code, 200, response.text)
        return [item["id"] for item in response.json()["items"]]

    async def test_seller_sees_all_and_buyers_see_their_own_latest_change_first(self):
        self.assertEqual(
            await self.ids(self.seller), [self.withdrawn, self.pending, self.others]
        )
        self.assertEqual(await self.ids(self.buyer), [self.withdrawn, self.pending])
        self.assertEqual(await self.ids(self.other), [self.others])

    async def test_response_has_offer_and_public_buyer_profile(self):
        response = await self.get(self.seller)
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        item = response.json()["items"][1]
        self.assertEqual(item["listing_id"], str(self.listing))
        self.assertEqual(item["buyer_id"], str(self.buyer))
        self.assertEqual(item["total_price"], "12.50")
        self.assertEqual(item["status"], "pending")
        self.assertEqual(item["comment"], "Hello")
        self.assertEqual(item["buyer"]["id"], str(self.buyer))
        self.assertEqual(item["buyer"]["name"], "Bea Buyer")
        self.assertNotIn("email", item["buyer"])

    async def test_pagination_counts_only_visible_proposals(self):
        page = (await self.get(self.seller, limit=1, offset=1)).json()
        self.assertEqual([item["id"] for item in page["items"]], [self.pending])
        self.assertEqual((page["total"], page["limit"], page["offset"]), (3, 1, 1))
        page = (await self.get(self.buyer, limit=1)).json()
        self.assertEqual(page["total"], 2)

    async def test_history_remains_after_listing_leaves_the_market(self):
        for status in ("hidden", "sold", "archived"):
            with self.subTest(status=status):
                async with self.engine.begin() as connection:
                    await connection.execute(
                        update(Listing)
                        .where(Listing.id == self.listing)
                        .values(status=status)
                    )
                self.assertEqual(len(await self.ids(self.seller)), 3)
                self.assertEqual(len(await self.ids(self.buyer)), 2)

    async def test_unknown_listing_looks_like_one_without_proposals(self):
        unknown = await self.get(self.other, listing=uuid4())
        not_visible = await self.get(self.other, listing=self.second_listing)
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(
            unknown.json(), {"items": [], "total": 0, "limit": 20, "offset": 0}
        )
        self.assertEqual(not_visible.json(), unknown.json())

    async def test_requires_sign_in_and_valid_parameters(self):
        self.assertEqual((await self.get()).status_code, 401)
        for params in (
            {"listing": "not-a-uuid"},
            {"limit": 0},
            {"limit": 101},
            {"offset": -1},
        ):
            with self.subTest(params=params):
                self.assertEqual(
                    (await self.get(self.buyer, **params)).status_code, 422
                )
        async with self.engine.begin() as connection:
            await connection.execute(
                update(User).where(User.id == self.buyer).values(status="banned")
            )
        self.assertEqual((await self.get(self.buyer)).status_code, 403)
