import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import delete, event, insert, update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main as api
from app.db.session import create_database_engine, database_url
from app.models.listing import Listing
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from seeds.listings import read_listings, seed_listings
from seeds.users import read_users, seed_users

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
