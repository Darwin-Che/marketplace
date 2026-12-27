"""Proposal lists: who sees which proposals, and in what order."""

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
from app.models.listing_image import ListingImage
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
            self.region = await connection.scalar(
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
                        region_id=self.region,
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
            self.second = await self.add_proposal(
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

    async def groups(self, side, user, **params) -> list[tuple[str, list[str]]]:
        response = await self.get_groups(side, user, **params)
        self.assertEqual(response.status_code, 200, response.text)
        return [
            (group["listing"]["id"], [item["id"] for item in group["proposals"]])
            for group in response.json()["items"]
        ]

    async def get_groups(self, side, user=None, **params):
        headers = {}
        if user:
            token = issue_session_token(str(user), self.settings)
            headers["Authorization"] = f"Bearer {token}"
        return await self.client.get(
            f"/proposals/{side}", params=params, headers=headers
        )

    async def test_groups_put_the_latest_change_first(self):
        chair, lamp = str(self.listing), str(self.second_listing)
        self.assertEqual(
            await self.groups("seller", self.seller),
            [
                (lamp, [self.second]),
                (chair, [self.withdrawn, self.pending, self.others]),
            ],
        )
        self.assertEqual(
            await self.groups("buyer", self.buyer),
            [(lamp, [self.second]), (chair, [self.withdrawn, self.pending])],
        )
        # A new change on the chair moves its whole group to the top.
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Proposal)
                .where(Proposal.id == UUID(self.others))
                .values(status="rejected", updated_at=START + timedelta(hours=1))
            )
        self.assertEqual(
            await self.groups("seller", self.seller),
            [
                (chair, [self.others, self.withdrawn, self.pending]),
                (lamp, [self.second]),
            ],
        )
        # The buyer cannot notice a change to somebody else's proposal.
        self.assertEqual((await self.groups("buyer", self.buyer))[0][0], lamp)

    async def test_buying_and_selling_are_separate_for_one_user(self):
        async with self.engine.begin() as connection:
            desk = await connection.scalar(
                insert(Listing)
                .values(title="Desk", publisher_id=self.buyer, region_id=self.region)
                .returning(Listing.id)
            )
            offer = await self.add_proposal(
                connection, self.seller, created=50, updated=50, listing_id=desk
            )
        expected = [(str(desk), [offer])]
        self.assertEqual(await self.groups("seller", self.buyer), expected)
        self.assertEqual(await self.groups("buyer", self.seller), expected)
        self.assertEqual(len(await self.groups("buyer", self.buyer)), 2)
        self.assertEqual(await self.groups("seller", self.other), [])

    async def test_group_pages_count_listings_and_keep_groups_whole(self):
        page = (await self.get_groups("seller", self.seller, limit=1, offset=1)).json()
        self.assertEqual((page["total"], page["limit"], page["offset"]), (2, 1, 1))
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(len(page["items"][0]["proposals"]), 3)
        page = (await self.get_groups("seller", self.seller, offset=2)).json()
        self.assertEqual((page["items"], page["total"]), ([], 2))

    async def test_group_shows_a_listing_that_left_the_market(self):
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Listing)
                .where(Listing.id == self.second_listing)
                .values(status="sold", description="Private now")
            )
            await connection.execute(
                insert(ListingImage),
                [
                    {
                        "listing_id": self.second_listing,
                        "url": url,
                        "position": position,
                    }
                    for position, url in ((1, "https://x/b"), (0, "https://x/a"))
                ],
            )
        response = await self.get_groups("buyer", self.buyer)
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        lamp, chair = response.json()["items"]
        self.assertEqual(
            lamp["listing"],
            {
                "id": str(self.second_listing),
                "title": "Lamp",
                "cover_image": "https://x/a",
                "status": "sold",
                "publisher": {"id": str(self.seller), "name": "seller"},
            },
        )
        self.assertEqual(chair["listing"]["cover_image"], "")
        self.assertEqual(lamp["proposals"][0]["buyer"]["name"], "Bea Buyer")
        self.assertNotIn("email", lamp["proposals"][0]["buyer"])

    async def test_groups_require_sign_in_and_valid_pages(self):
        for side in ("buyer", "seller"):
            with self.subTest(side=side):
                self.assertEqual((await self.get_groups(side)).status_code, 401)
                for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
                    response = await self.get_groups(side, self.buyer, **params)
                    self.assertEqual(response.status_code, 422)

    async def get_detail(self, proposal_id, user=None):
        headers = {}
        if user:
            token = issue_session_token(str(user), self.settings)
            headers["Authorization"] = f"Bearer {token}"
        return await self.client.get(f"/proposals/{proposal_id}", headers=headers)

    async def test_detail_is_the_same_offer_from_either_side(self):
        # Both sides can still open it after the listing leaves the market.
        async with self.engine.begin() as connection:
            await connection.execute(update(Listing).values(status="sold"))
        response = await self.get_detail(self.pending, self.buyer)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        detail = response.json()
        self.assertEqual(detail["id"], self.pending)
        self.assertEqual(detail["comment"], "Hello")
        self.assertEqual(detail["viewer"], "buyer")
        self.assertEqual(detail["buyer"]["name"], "Bea Buyer")
        self.assertEqual(detail["seller"]["id"], str(self.seller))
        self.assertEqual(detail["listing"]["title"], "Chair")
        self.assertEqual(detail["listing"]["status"], "sold")
        for person in ("buyer", "seller"):
            self.assertNotIn("email", detail[person])

        from_seller = (await self.get_detail(self.pending, self.seller)).json()
        self.assertEqual(from_seller, detail | {"viewer": "seller"})

    async def test_detail_is_hidden_from_everyone_else(self):
        outsider = await self.get_detail(self.pending, self.other)
        unknown = await self.get_detail(uuid4(), self.buyer)
        self.assertEqual(outsider.status_code, 404)
        self.assertEqual(outsider.json(), unknown.json())
        self.assertEqual((await self.get_detail(self.pending)).status_code, 401)
        self.assertEqual(
            (await self.get_detail("not-a-uuid", self.buyer)).status_code, 422
        )
