import asyncio
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import delete, event, func, insert, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main as api
from app.api.auth import get_auth_settings
from app.auth_tokens import issue_session_token
from app.db.session import create_database_engine, database_url
from app.models.listing import Listing
from app.models.listing_creation import ListingCreation
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from fakes import make_settings
from seeds.listings import read_listings, seed_listings
from seeds.users import read_users, seed_users
from test_create_listing import listing_input

BACKEND_DIR = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test listing API reads against PostgreSQL",
)
class ListingsDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = "test_listings_api_" + uuid4().hex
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
        await self.enterAsyncContext(api.lifespan(api.app))
        self.client = await self.enterAsyncContext(
            AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test")
        )

    async def drop_schema(self):
        async with self.admin.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def creation_request(self, *, key=None, publisher_id=None, **values):
        fixture = self.fixtures[0].data
        settings = make_settings()
        api.app.dependency_overrides[get_auth_settings] = lambda: settings
        self.addCleanup(api.app.dependency_overrides.clear)
        detail = (await self.client.get("/listings/" + str(fixture.id))).json()
        token = issue_session_token(str(publisher_id or fixture.publisher_id), settings)
        return await self.client.post(
            "/listings",
            json=listing_input(**({"region_id": detail["region"]["id"]} | values)),
            headers={
                "Authorization": f"Bearer {token}",
                "Idempotency-Key": str(key or uuid4()),
            },
        )

    async def test_create_persists_listing_and_logistics_with_authenticated_owner(self):
        for status in ("available", "hidden"):
            response = await self.creation_request(
                status=status,
                logistics=[
                    {"method": "pickup"},
                    {"method": "delivery", "max_distance_km": 12.5},
                ],
            )
            self.assertEqual(response.status_code, 201, response.text)
            item = response.json()
            self.assertEqual(
                item["publisher"]["id"], str(self.fixtures[0].data.publisher_id)
            )
            self.assertEqual(item["price"], 45.25)
            self.assertEqual(item["title"], "A chair")
            self.assertEqual(item["images"], [])
            self.assertEqual(item["cover_image"], "")
            self.assertEqual(item["status"], status)
            self.assertTrue(item["created_at"])
            async with self.engine.connect() as connection:
                stored = (
                    await connection.execute(
                        select(Listing.__table__).where(Listing.id == UUID(item["id"]))
                    )
                ).one()
                self.assertEqual(stored.quantity, 2)
                options = (
                    await connection.execute(
                        select(
                            ListingLogistics.method, ListingLogistics.max_distance_km
                        ).where(ListingLogistics.listing_id == stored.id)
                    )
                ).all()
                self.assertEqual(dict(options), {"pickup": None, "delivery": 12.5})
            public = await self.client.get("/listings/" + item["id"])
            self.assertEqual(public.status_code, 200 if status == "available" else 404)
            page = (await self.client.get("/listings?limit=100")).json()
            self.assertEqual(
                item["id"] in {row["id"] for row in page["items"]},
                status == "available",
            )

    async def test_failed_logistics_insert_rolls_back_the_listing(self):
        key = uuid4()
        async with self.engine.connect() as connection:
            before = await connection.scalar(select(func.count()).select_from(Listing))

        def fail_logistics(
            connection, cursor, statement, parameters, context, executemany
        ):
            if statement.startswith("INSERT INTO listing_logistics"):
                raise OperationalError(statement, {}, Exception("simulated failure"))

        event.listen(self.engine.sync_engine, "before_cursor_execute", fail_logistics)
        try:
            with self.assertLogs("app", level="ERROR"):
                response = await self.creation_request(key=key)
            self.assertEqual(response.status_code, 503)
        finally:
            event.remove(
                self.engine.sync_engine, "before_cursor_execute", fail_logistics
            )
        async with self.engine.connect() as connection:
            after = await connection.scalar(select(func.count()).select_from(Listing))
        self.assertEqual(after, before)
        async with self.engine.connect() as connection:
            self.assertEqual(
                await connection.scalar(
                    select(func.count()).select_from(ListingCreation)
                ),
                0,
            )
        retry = await self.creation_request(key=key)
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual((await self.creation_request(key=key)).json(), retry.json())

    async def test_concurrent_retries_return_one_original_response(self):
        key = uuid4()
        responses = await asyncio.gather(
            *(self.creation_request(key=key, status="hidden") for _ in range(8))
        )
        for response in responses:
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(response.json(), responses[0].json())
        saved = responses[0].json()
        async with self.engine.begin() as connection:
            self.assertEqual(
                await connection.scalar(select(func.count()).select_from(Listing)),
                len(self.fixtures) + 1,
            )
            self.assertEqual(
                await connection.scalar(
                    select(func.count()).select_from(ListingCreation)
                ),
                1,
            )
            await connection.execute(
                update(Listing)
                .where(Listing.id == UUID(saved["id"]))
                .values(title="Edited later", status="sold")
            )
        # Replay remains the original creation result even after the listing changes.
        self.assertEqual(
            (await self.creation_request(key=key, status="hidden")).json(), saved
        )
        conflict = await self.creation_request(
            key=key, status="hidden", title="Different chair"
        )
        self.assertEqual(conflict.status_code, 409)

    async def test_concurrent_different_payloads_only_create_one_listing(self):
        key = uuid4()
        responses = await asyncio.gather(
            self.creation_request(key=key, title="First"),
            self.creation_request(key=key, title="Second"),
        )
        self.assertEqual(
            sorted(response.status_code for response in responses), [201, 409]
        )
        async with self.engine.connect() as connection:
            self.assertEqual(
                await connection.scalar(select(func.count()).select_from(Listing)),
                len(self.fixtures) + 1,
            )

    async def test_keys_are_scoped_to_publisher_and_new_keys_allow_identical_listings(
        self,
    ):
        key = uuid4()
        first = await self.creation_request(key=key)
        publisher = next(
            item.data.publisher_id
            for item in self.fixtures
            if item.data.publisher_id != self.fixtures[0].data.publisher_id
        )
        second = await self.creation_request(key=key, publisher_id=publisher)
        third = await self.creation_request()
        for response in (first, second, third):
            self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(second.json()["publisher"]["id"], str(publisher))
        self.assertEqual(
            len({response.json()["id"] for response in (first, second, third)}), 3
        )

    async def test_invalid_region_does_not_reserve_key_and_price_is_normalized(self):
        key = uuid4()
        invalid = await self.creation_request(key=key, region_id=str(uuid4()))
        self.assertEqual(invalid.status_code, 422)
        saved = await self.creation_request(key=key, price="45.250")
        self.assertEqual(saved.status_code, 201, saved.text)
        self.assertEqual(
            (await self.creation_request(key=key, price="45.25")).json(), saved.json()
        )

    async def test_pagination_orders_dates_then_uuid_and_preserves_total(self):
        # Force a date tie so the database UUID tie-breaker is exercised.
        tied = [self.fixtures[0].data.id, self.fixtures[1].data.id]
        same_time = max(item.data.created_at for item in self.fixtures)
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Listing).where(Listing.id.in_(tied)).values(created_at=same_time)
            )
        first = (await self.client.get("/listings")).json()
        second = (await self.client.get("/listings?offset=20")).json()
        self.assertEqual((first["total"], first["limit"], first["offset"]), (36, 20, 0))
        self.assertEqual((len(first["items"]), len(second["items"])), (20, 16))
        items = first["items"] + second["items"]
        self.assertEqual(len({item["id"] for item in items}), 36)
        keys = [(item["created_at"], item["id"]) for item in items]
        self.assertEqual(keys, sorted(keys, reverse=True))
        self.assertEqual(
            (await self.client.get("/listings?offset=100")).json(),
            {"items": [], "total": 36, "limit": 20, "offset": 100},
        )
        self.assertEqual(
            len((await self.client.get("/listings?limit=100")).json()["items"]), 36
        )

    async def test_detail_maps_all_relationships_and_preserves_postal_zeros(self):
        fixture = next(
            item.data
            for item in self.fixtures
            if item.data.region.postal_code == "02108"
        )
        async with self.engine.begin() as connection:
            await connection.execute(
                insert(ListingImage).values(
                    listing_id=fixture.id,
                    position=4,
                    url="https://example.com/detail.jpg",
                )
            )
        response = await self.client.get("/listings/" + str(fixture.id))
        self.assertEqual(response.status_code, 200)
        item = response.json()
        self.assertEqual(item["id"], str(fixture.id))
        self.assertEqual(item["publisher"]["id"], str(fixture.publisher_id))
        self.assertEqual(item["publisher"]["name"], "alex_morgan")
        self.assertEqual(item["region"]["postal_code"], "02108")
        self.assertEqual(item["region"]["label"], "Boston, MA, 02108")
        self.assertEqual(UUID(item["region"]["id"]).version, 4)
        self.assertEqual(item["price"], float(fixture.price))
        self.assertEqual(
            item["images"],
            [str(fixture.images[0].url), "https://example.com/detail.jpg"],
        )
        self.assertEqual(item["cover_image"], item["images"][0])
        self.assertEqual(
            {row["method"]: row["max_distance_km"] for row in item["logistics"]},
            {row.method: row.max_distance_km for row in fixture.logistics},
        )
        city_only = next(
            item.data for item in self.fixtures if item.data.region.postal_code is None
        )
        self.assertIsNone(
            (await self.client.get("/listings/" + str(city_only.id))).json()["region"][
                "postal_code"
            ]
        )
        free = next(item.data for item in self.fixtures if item.data.price == 0)
        self.assertEqual(
            (await self.client.get("/listings/" + str(free.id))).json()["price"], 0
        )

    async def test_private_missing_and_malformed_details_return_404(self):
        private_ids = set()
        async with self.engine.begin() as connection:
            for fixture, status in zip(
                self.fixtures[:3], ("hidden", "sold", "archived")
            ):
                private_ids.add(str(fixture.data.id))
                await connection.execute(
                    update(Listing)
                    .where(Listing.id == fixture.data.id)
                    .values(status=status)
                )
        page = (await self.client.get("/listings?limit=100")).json()
        self.assertEqual(page["total"], 33)
        self.assertFalse(private_ids.intersection(item["id"] for item in page["items"]))
        for listing_id in [*private_ids, str(uuid4()), "not-a-uuid"]:
            with self.subTest(listing_id=listing_id):
                response = await self.client.get("/listings/" + listing_id)
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json(), {"detail": "Listing not found"})

    async def test_empty_database_and_listings_without_children(self):
        fixture = self.fixtures[0].data
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(ListingImage).where(ListingImage.listing_id == fixture.id)
            )
            await connection.execute(
                delete(ListingLogistics).where(
                    ListingLogistics.listing_id == fixture.id
                )
            )
        response = await self.client.get("/listings/" + str(fixture.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["images"], [])
        self.assertEqual(response.json()["logistics"], [])
        self.assertEqual(response.json()["cover_image"], "")
        async with self.engine.begin() as connection:
            await connection.execute(delete(Listing))
        self.assertEqual(
            (await self.client.get("/listings")).json(),
            {"items": [], "total": 0, "limit": 20, "offset": 0},
        )

    async def test_database_changes_are_visible_on_next_request(self):
        fixture = self.fixtures[0].data
        self.assertEqual(
            (await self.client.get("/listings/" + str(fixture.id))).json()["title"],
            fixture.title,
        )
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Listing)
                .where(Listing.id == fixture.id)
                .values(title="Updated in PostgreSQL", price=0)
            )
        item = (await self.client.get("/listings/" + str(fixture.id))).json()
        self.assertEqual(item["title"], "Updated in PostgreSQL")
        self.assertEqual(item["price"], 0)
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Listing).where(Listing.id == fixture.id).values(status="sold")
            )
        self.assertEqual(
            (await self.client.get("/listings/" + str(fixture.id))).status_code, 404
        )
        self.assertEqual((await self.client.get("/listings")).json()["total"], 35)

    async def test_related_queries_do_not_grow_with_page_size(self):
        queries = []

        def record_query(
            connection, cursor, statement, parameters, context, executemany
        ):
            queries.append(statement)

        event.listen(self.engine.sync_engine, "before_cursor_execute", record_query)
        try:
            self.assertEqual(
                (await self.client.get("/listings?limit=1")).status_code, 200
            )
            small = len(queries)
            queries.clear()
            self.assertEqual(
                (await self.client.get("/listings?limit=20")).status_code, 200
            )
            self.assertEqual(len(queries), small)
            self.assertLessEqual(small, 5)
        finally:
            event.remove(self.engine.sync_engine, "before_cursor_execute", record_query)
