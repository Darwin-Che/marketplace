import asyncio
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import delete, event, func, insert, select, text, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main as api
from app.api.auth import get_auth_settings
from app.asset_storage import UploadMissing, get_asset_storage
from app.auth_tokens import issue_session_token
from app.db.session import create_database_engine, database_url
from app.image_processing import InvalidImage
from app.models.asset import Asset
from app.models.listing import Listing
from app.models.listing_creation import ListingCreation
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from app.models.user import User
from app.repositories import search_embedding as semantic
from app.repositories.search_bm25 import search_bm25
from fakes import make_settings
from seeds.listings import read_listings, seed_listings
from seeds.users import read_users, seed_users
from test_create_listing import listing_input

BACKEND_DIR = Path(__file__).resolve().parents[1]


class FakeImageStorage:
    error = None
    calls = 0

    def upload_ticket(self, key):
        return "https://storage.example/upload", {"x-goog-if-generation-match": "0"}

    def process(self, raw_key, processed_key, size):
        self.calls += 1
        if self.error:
            raise self.error
        return "101", "102"

    def image_url(self, key, generation):
        issued = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        return f"https://storage.example/processed.webp?X-Goog-Date={issued}&X-Goog-Expires=43200"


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
        # A configured development model must not race the test vectors or
        # contact an external provider while seeding this isolated schema.
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "SEARCH_EMBEDDING_BASE_URL": "",
                    "SEARCH_EMBEDDING_MIN_SIMILARITY": "",
                },
            )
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

    def image_auth(self):
        settings = make_settings()
        api.app.dependency_overrides[get_auth_settings] = lambda: settings
        self.addCleanup(api.app.dependency_overrides.clear)
        storage = FakeImageStorage()
        api.app.dependency_overrides[get_asset_storage] = lambda: storage
        token = issue_session_token(str(self.fixtures[0].data.publisher_id), settings)
        return storage, {"Authorization": f"Bearer {token}"}

    async def test_blocking_completion_and_ordered_atomic_attachment(self):
        storage, headers = self.image_auth()
        ids = []
        for _ in range(2):
            body = {"upload_id": str(uuid4()), "size": 1024}
            first = await self.client.post("/assets", json=body, headers=headers)
            self.assertEqual(first.status_code, 201, first.text)
            ticket = first.json()
            repeat = await self.client.post("/assets", json=body, headers=headers)
            self.assertEqual(repeat.json()["id"], ticket["id"])
            asset_id = ticket["id"]
            unfinished = await self.creation_request(image_ids=[asset_id])
            self.assertEqual(unfinished.status_code, 422)
            ready = await self.client.post(
                f"/assets/{asset_id}/complete", headers=headers
            )
            self.assertEqual(ready.status_code, 200, ready.text)
            self.assertEqual(ready.json()["status"], "ready")
            self.assertEqual(
                (
                    await self.client.post(
                        f"/assets/{asset_id}/complete", headers=headers
                    )
                ).json(),
                ready.json(),
            )
            self.assertEqual(
                (await self.client.get(f"/assets/{asset_id}/image")).status_code, 404
            )
            image_response = await self.client.get(
                f"/assets/{asset_id}/image", headers=headers
            )
            self.assertEqual(image_response.status_code, 307)
            self.assertEqual(image_response.headers["vary"], "Cookie, Authorization")
            cache_seconds = int(
                image_response.headers["cache-control"].split("max-age=")[1]
            )
            self.assertTrue(43190 <= cache_seconds <= 43199)
            ids.insert(0, asset_id)
        self.assertEqual(storage.calls, 2)
        key = uuid4()
        response = await self.creation_request(key=key, image_ids=ids)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(
            response.json()["images"],
            [f"/api/assets/{asset_id}/image" for asset_id in ids],
        )
        self.assertEqual(
            (await self.creation_request(key=key, image_ids=ids)).json(),
            response.json(),
        )
        self.assertEqual((await self.creation_request(image_ids=ids)).status_code, 422)
        for asset_id in ids:
            self.assertEqual(
                (await self.client.get(f"/assets/{asset_id}/image")).status_code, 307
            )
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    select(Asset.status, Asset.listing_id).where(
                        Asset.id.in_([UUID(id) for id in ids])
                    )
                )
            ).all()
            self.assertTrue(
                all(
                    status == "attached" and str(listing_id) == response.json()["id"]
                    for status, listing_id in rows
                )
            )

    async def test_completion_failures_are_retryable_or_rejected(self):
        storage, headers = self.image_auth()
        for error, code, state in (
            (UploadMissing(), 409, "pending"),
            (RuntimeError("storage unavailable"), 503, "pending"),
            (InvalidImage("Corrupt image"), 422, "failed"),
        ):
            asset_id = (
                await self.client.post(
                    "/assets",
                    json={"upload_id": str(uuid4()), "size": 1024},
                    headers=headers,
                )
            ).json()["id"]
            storage.error = error
            if code == 503:
                with self.assertLogs("app", level="ERROR"):
                    result = await self.client.post(
                        f"/assets/{asset_id}/complete", headers=headers
                    )
            else:
                result = await self.client.post(
                    f"/assets/{asset_id}/complete", headers=headers
                )
            self.assertEqual(result.status_code, code, result.text)
            async with self.engine.connect() as connection:
                self.assertEqual(
                    await connection.scalar(
                        select(Asset.status).where(Asset.id == UUID(asset_id))
                    ),
                    state,
                )
            storage.error = None
            retry = await self.client.post(
                f"/assets/{asset_id}/complete", headers=headers
            )
            self.assertEqual(retry.status_code, 422 if state == "failed" else 200)

    async def test_unattached_image_cache_is_limited_by_asset_expiration(self):
        storage, headers = self.image_auth()
        asset_id = (
            await self.client.post(
                "/assets", json={"upload_id": str(uuid4()), "size": 1}, headers=headers
            )
        ).json()["id"]
        self.assertEqual(
            (
                await self.client.post(f"/assets/{asset_id}/complete", headers=headers)
            ).status_code,
            200,
        )
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Asset)
                .where(Asset.id == UUID(asset_id))
                .values(expires_at=datetime.now(timezone.utc) + timedelta(minutes=2))
            )
        response = await self.client.get(f"/assets/{asset_id}/image", headers=headers)
        self.assertEqual(response.status_code, 307)
        cache_seconds = int(response.headers["cache-control"].split("max-age=")[1])
        self.assertTrue(0 < cache_seconds <= 120)

    async def test_asset_ownership_expiration_and_limits(self):
        from datetime import datetime, timezone

        storage, headers = self.image_auth()
        self.assertEqual(
            (
                await self.client.post(
                    "/assets", json={"upload_id": str(uuid4()), "size": 1}
                )
            ).status_code,
            401,
        )
        for size in (0, 10 * 1024 * 1024 + 1, True):
            self.assertEqual(
                (
                    await self.client.post(
                        "/assets",
                        json={"upload_id": str(uuid4()), "size": size},
                        headers=headers,
                    )
                ).status_code,
                422,
            )
        asset_id = (
            await self.client.post(
                "/assets", json={"upload_id": str(uuid4()), "size": 1}, headers=headers
            )
        ).json()["id"]
        other = next(
            item.data.publisher_id
            for item in self.fixtures
            if item.data.publisher_id != self.fixtures[0].data.publisher_id
        )
        stranger = {
            "Authorization": "Bearer "
            + issue_session_token(str(other), make_settings())
        }
        self.assertEqual(
            (
                await self.client.post(f"/assets/{asset_id}/complete", headers=stranger)
            ).status_code,
            404,
        )
        self.assertEqual(
            (
                await self.creation_request(publisher_id=other, image_ids=[asset_id])
            ).status_code,
            422,
        )
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Asset)
                .where(Asset.id == UUID(asset_id))
                .values(expires_at=datetime(2000, 1, 1, tzinfo=timezone.utc))
            )
        self.assertEqual(
            (
                await self.client.post(f"/assets/{asset_id}/complete", headers=headers)
            ).status_code,
            422,
        )
        self.assertEqual(storage.calls, 0)

    async def test_completion_does_not_hold_database_lock_during_processing(self):
        import threading

        storage, headers = self.image_auth()
        asset_id = (
            await self.client.post(
                "/assets", json={"upload_id": str(uuid4()), "size": 1}, headers=headers
            )
        ).json()["id"]
        started, release = threading.Event(), threading.Event()

        def process(*args):
            started.set()
            if not release.wait(5):
                raise RuntimeError("Test processing timed out")
            return "1", "2"

        storage.process = process
        first = asyncio.create_task(
            self.client.post(f"/assets/{asset_id}/complete", headers=headers)
        )
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 5))
            second = await self.client.post(
                f"/assets/{asset_id}/complete", headers=headers
            )
            self.assertEqual(second.status_code, 409)
        finally:
            release.set()
        self.assertEqual((await first).status_code, 200)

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

    async def test_my_listings_are_scoped_to_owner_in_all_statuses_with_pagination(
        self,
    ):
        publisher = self.fixtures[0].data.publisher_id
        headers = {
            "Authorization": "Bearer "
            + issue_session_token(str(publisher), make_settings())
        }
        self.enterContext(
            patch.dict(
                api.app.dependency_overrides,
                {get_auth_settings: lambda: make_settings()},
            )
        )
        own = [
            item.data for item in self.fixtures if item.data.publisher_id == publisher
        ]
        async with self.engine.begin() as connection:
            await connection.execute(
                update(Listing).where(Listing.id == own[0].id).values(status="hidden")
            )
        expected = sorted(
            own, key=lambda item: (item.created_at, item.id), reverse=True
        )
        first = await self.client.get("/listings/mine?limit=1", headers=headers)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["total"], len(expected))
        self.assertEqual(
            [item["id"] for item in first.json()["items"]],
            [str(item.id) for item in expected[:1]],
        )
        rest = (
            await self.client.get("/listings/mine?limit=100&offset=1", headers=headers)
        ).json()
        self.assertEqual(
            [item["id"] for item in rest["items"]],
            [str(item.id) for item in expected[1:]],
        )
        self.assertTrue(
            all(item["publisher"]["id"] == str(publisher) for item in rest["items"])
        )

    async def test_edit_all_fields_and_statuses_preserves_publication_date_and_privacy(
        self,
    ):
        _, headers = self.image_auth()
        listing_id = str(self.fixtures[0].data.id)
        url = f"/listings/{listing_id}"
        initial = (await self.client.get(url + "/edit", headers=headers)).json()
        other = next(
            item.data
            for item in self.fixtures
            if item.data.publisher_id != self.fixtures[0].data.publisher_id
        )
        stranger = {
            "Authorization": "Bearer "
            + issue_session_token(str(other.publisher_id), make_settings())
        }
        other_region = (await self.client.get(f"/listings/{other.id}")).json()[
            "region"
        ]["id"]
        body = listing_input(
            region_id=other_region,
            image_ids=initial["image_ids"],
            title="Edited chair",
            price="12.50",
            quantity=4,
            description="Updated description",
            logistics=[{"method": "delivery", "max_distance_km": 25}],
        )
        for status in ("hidden", "sold", "archived", "available"):
            body["status"] = status
            saved = await self.client.put(url, headers=headers, json=body)
            self.assertEqual(saved.status_code, 200, saved.text)
            item = saved.json()
            self.assertEqual(item["created_at"], initial["created_at"])
            self.assertNotEqual(item["updated_at"], initial["updated_at"])
            self.assertEqual(item["title"], "Edited chair")
            self.assertEqual(item["description"], "Updated description")
            self.assertEqual((item["price"], item["quantity"]), (12.5, 4))
            self.assertEqual(item["region"]["id"], other_region)
            self.assertEqual(
                item["logistics"], [{"method": "delivery", "max_distance_km": 25}]
            )
            self.assertEqual(item["images"], initial["images"])
            self.assertEqual(item["image_ids"], initial["image_ids"])
            self.assertEqual(item["status"], status)
            self.assertEqual(
                (await self.client.get(url)).status_code,
                200 if status == "available" else 404,
            )
            self.assertEqual(
                (await self.client.get(url, headers=stranger)).status_code,
                200 if status == "available" else 404,
            )
            self.assertEqual(
                (await self.client.get(url, headers=headers)).status_code, 200
            )
            self.assertEqual(
                (await self.client.get(url + "/edit", headers=stranger)).status_code,
                404,
            )
            self.assertEqual(
                (await self.client.put(url, headers=stranger, json=body)).status_code,
                404,
            )
            own = (
                await self.client.get("/listings/mine?limit=100", headers=headers)
            ).json()
            self.assertIn(listing_id, [row["id"] for row in own["items"]])
        self.assertEqual((await self.client.put(url, json=body)).status_code, 401)
        for extra in (
            {"created_at": initial["created_at"]},
            {"publisher_id": str(other.publisher_id)},
            {"status": "invalid"},
            {"image_ids": initial["image_ids"] * 2},
        ):
            self.assertEqual(
                (
                    await self.client.put(url, headers=headers, json=body | extra)
                ).status_code,
                422,
            )

    async def test_edit_images_reorder_remove_attach_and_retry_without_reupload(self):
        _, headers = self.image_auth()
        listing_id = str(self.fixtures[0].data.id)
        url = f"/listings/{listing_id}"
        initial = (await self.client.get(url + "/edit", headers=headers)).json()
        new_ids = []
        for _ in range(2):
            ticket = (
                await self.client.post(
                    "/assets",
                    headers=headers,
                    json={"upload_id": str(uuid4()), "size": 1},
                )
            ).json()
            ready = await self.client.post(
                f"/assets/{ticket['id']}/complete", headers=headers
            )
            self.assertEqual(ready.status_code, 200, ready.text)
            new_ids.append(ticket["id"])
        body = listing_input(
            region_id=initial["region"]["id"],
            image_ids=[new_ids[0], *initial["image_ids"], new_ids[1]],
        )
        first = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(first.status_code, 200, first.text)
        saved = first.json()
        retry = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["image_ids"], saved["image_ids"])
        self.assertEqual(saved["cover_image"], f"/api/assets/{new_ids[0]}/image")
        body["image_ids"] = list(reversed(saved["image_ids"]))
        reordered = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(reordered.status_code, 200, reordered.text)
        self.assertEqual(reordered.json()["images"], list(reversed(saved["images"])))
        body["image_ids"] = []
        removed = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(removed.json()["images"], [])
        async with self.engine.connect() as connection:
            states = (
                await connection.execute(
                    select(Asset.status, Asset.listing_id).where(
                        Asset.id.in_([UUID(value) for value in new_ids])
                    )
                )
            ).all()
        self.assertEqual(states, [("deleting", None), ("deleting", None)])

    async def test_edit_rejects_foreign_images_and_invalid_region_without_changes(self):
        _, headers = self.image_auth()
        url = f"/listings/{self.fixtures[0].data.id}"
        initial = (await self.client.get(url + "/edit", headers=headers)).json()
        other = (await self.client.get(f"/listings/{self.fixtures[1].data.id}")).json()
        async with self.engine.connect() as connection:
            foreign_id = await connection.scalar(
                select(ListingImage.id).where(
                    ListingImage.listing_id == UUID(other["id"])
                )
            )
        for extra in ({"region_id": str(uuid4())}, {"image_ids": [str(foreign_id)]}):
            body = listing_input(
                **(
                    {
                        "region_id": initial["region"]["id"],
                        "image_ids": initial["image_ids"],
                    }
                    | extra
                )
            )
            result = await self.client.put(url, headers=headers, json=body)
            self.assertEqual(result.status_code, 422, result.text)
            self.assertEqual(
                (await self.client.get(url + "/edit", headers=headers)).json(), initial
            )

    async def test_edit_failure_rolls_back_fields_and_images(self):
        _, headers = self.image_auth()
        url = f"/listings/{self.fixtures[0].data.id}"
        initial = (await self.client.get(url + "/edit", headers=headers)).json()

        def fail(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO listing_logistics"):
                raise OperationalError(statement, {}, Exception("simulated failure"))

        event.listen(self.engine.sync_engine, "before_cursor_execute", fail)
        try:
            with self.assertLogs("app", level="ERROR"):
                response = await self.client.put(
                    url,
                    headers=headers,
                    json=listing_input(region_id=initial["region"]["id"], image_ids=[]),
                )
            self.assertEqual(response.status_code, 503)
        finally:
            event.remove(self.engine.sync_engine, "before_cursor_execute", fail)
        self.assertEqual(
            (await self.client.get(url + "/edit", headers=headers)).json(), initial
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

    async def test_bm25_indexes_title_and_description_and_filters_before_limit(self):
        good, other = self.fixtures[0].data, self.fixtures[1].data
        async with self.engine.begin() as conn:
            await conn.execute(
                update(Listing).where(Listing.id == good.id).values(title="Zorplamp")
            )
            await conn.execute(
                update(Listing)
                .where(Listing.id == other.id)
                .values(description="Blue zorplamp")
            )

        async with api.app.state.sessions() as session:
            ids = await search_bm25(session, "ZORPLAMP")
            self.assertCountEqual(ids, [good.id, other.id])
            self.assertEqual(await search_bm25(session, "  "), [])
            self.assertEqual(await search_bm25(session, "zorplamp", 1), ids[:1])
        for status in ("hidden", "sold", "archived"):
            async with self.engine.begin() as conn:
                await conn.execute(
                    update(Listing).where(Listing.id == good.id).values(status=status)
                )
            async with api.app.state.sessions() as session:
                self.assertEqual(await search_bm25(session, "zorplamp", 1), [other.id])
        async with self.engine.begin() as conn:
            await conn.execute(
                update(User)
                .where(User.id == other.publisher_id)
                .values(status="banned")
            )
        async with api.app.state.sessions() as session:
            self.assertEqual(await search_bm25(session, "zorplamp"), [])

    async def test_suggestions_rank_distinct_public_titles_and_match_literals(self):
        seller = self.fixtures[0].data.publisher_id
        banned = next(
            f.data.publisher_id for f in self.fixtures if f.data.publisher_id != seller
        )
        # Build a controlled catalog in the isolated test schema, oldest first.
        titles = [
            "BOOK",
            "Blue chair",
            "A bike",
            "Book",
            "City bike",
            "Wood bench",
            "Black mug",
            "E-Bike",
            "Table",
            "Rate 90%",
            "Rate 90_",
            "Rate 90x",
            "C++ notes",
            "Set [new]",
            r"Case C:\temp",
            "Banned",
            "Behind",
            "Bought",
            "Backup",
        ]
        excluded = {"Behind": "hidden", "Bought": "sold", "Backup": "archived"}
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        async with self.engine.begin() as conn:
            await conn.execute(update(Listing).values(status="hidden"))
            await conn.execute(
                update(User).where(User.id == banned).values(status="banned")
            )
            region = await conn.scalar(select(Region.id).limit(1))
            await conn.execute(
                insert(Listing),
                [
                    {
                        "title": title,
                        "description": "Bike",
                        "publisher_id": banned if title == "Banned" else seller,
                        "region_id": region,
                        "status": excluded.get(title, "available"),
                        "created_at": start + timedelta(minutes=i),
                    }
                    for i, title in enumerate(titles)
                ],
            )

        async def suggestions(query):
            response = await self.client.get(
                "/listings/suggestions", params={"query": query}
            )
            self.assertEqual(response.status_code, 200)
            return response.json()

        with (
            patch("app.repositories.search.search_bm25") as bm25,
            patch.object(semantic, "embed_query") as embed,
        ):
            self.assertEqual(
                await suggestions(" b "),
                [
                    "Black mug",
                    "Book",
                    "Blue chair",
                    "E-Bike",
                    "Wood bench",
                    "City bike",
                ],
            )
            self.assertEqual(
                await suggestions("BIKE"), ["E-Bike", "City bike", "A bike"]
            )
            self.assertEqual(await suggestions("90%"), ["Rate 90%"])
            self.assertEqual(await suggestions("90_"), ["Rate 90_"])
            self.assertEqual(await suggestions("C++"), ["C++ notes"])
            self.assertEqual(await suggestions("blue ch"), ["Blue chair"])
            self.assertEqual(await suggestions("["), ["Set [new]"])
            self.assertEqual(await suggestions(r"C:\t"), [r"Case C:\temp"])
            self.assertEqual(await suggestions("ook"), [])
            self.assertEqual(await suggestions("b|.*"), [])
            self.assertEqual(await suggestions(".*"), [])
            bm25.assert_not_awaited()
            embed.assert_not_awaited()

    async def test_search_api_finds_new_listing_without_an_embedding(self):
        saved = await self.creation_request(title="Python GIL", description="Quizprep")
        self.assertEqual(saved.status_code, 201)
        for query in ("python", "quizprep"):
            response = await self.client.get(
                "/listings/search", params={"query": query}
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertIn(saved.json()["id"], [item["id"] for item in data["items"]])
            self.assertEqual(data["limit"], 20)
            self.assertEqual(data["offset"], 0)

    async def test_cosine_floor_precedes_fusion_total_and_pagination(self):
        # For query (1, 0), the four cosine similarities are 1, 0.6, ~0.196, 0.
        first, second, weak, unrelated = [f.data for f in self.fixtures[:4]]
        vectors = [
            (first, [1, 0]),
            (second, [3, 4]),
            (weak, [1, 5]),
            (unrelated, [0, 1]),
        ]
        async with self.engine.begin() as conn:
            await conn.execute(
                text("""
                    INSERT INTO listing_embeddings
                        (listing_id, embedding, search_revision)
                    VALUES (:id, CAST(CAST(:v AS text) AS public.vector), 1)
                """),
                [
                    {"id": item.id, "v": json.dumps(values + [0] * 382)}
                    for item, values in vectors
                ],
            )

        async def page(offset, query="zzsemanticonly"):
            response = await self.client.get(
                "/listings/search",
                params={"query": query, "limit": 1, "offset": offset},
            )
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            return data["total"], [row["id"] for row in data["items"]]

        with (
            patch.object(semantic, "embeddings_enabled", return_value=True),
            patch.object(semantic, "embed_query", return_value=[1.0] + [0.0] * 383),
        ):
            self.assertEqual(await page(0), (2, [str(first.id)]))
            self.assertEqual(await page(1), (2, [str(second.id)]))
            self.assertEqual(await page(2), (2, []))
            with patch.dict(os.environ, {"SEARCH_EMBEDDING_MIN_SIMILARITY": "0.8"}):
                self.assertEqual(await page(0), (1, [str(first.id)]))
                self.assertEqual(await page(1), (1, []))

        # An exact keyword match is still eligible when all vectors are unrelated.
        with (
            patch.object(semantic, "embeddings_enabled", return_value=True),
            patch.object(semantic, "embed_query", return_value=[-1.0] + [0.0] * 383),
        ):
            self.assertEqual(await page(0), (0, []))
            total, ids = await page(0, "camera")
            self.assertGreater(total, 0)
            self.assertTrue(ids)

    async def test_cosine_order_and_stale_hidden_and_banned_exclusions(self):
        first, second = self.fixtures[0].data, self.fixtures[1].data
        vector = [1.0] + [0.0] * 383
        other = [3.0, 4.0] + [0.0] * 382  # cosine similarity 0.6
        async with self.engine.begin() as conn:
            for item, values in ((first, vector), (second, other)):
                await conn.execute(
                    text("""
                        INSERT INTO listing_embeddings
                            (listing_id, embedding, search_revision)
                        VALUES (:id, CAST(CAST(:v AS text) AS public.vector), 1)
                    """),
                    {"id": item.id, "v": json.dumps(values)},
                )

        async def results():
            with (
                patch.object(semantic, "embeddings_enabled", return_value=True),
                patch.object(semantic, "embed_query", return_value=vector),
            ):
                async with api.app.state.sessions() as session:
                    return await semantic.search_embedding(session, "furniture")

        self.assertEqual(await results(), [first.id, second.id])
        async with self.engine.begin() as conn:
            await conn.execute(
                update(Listing).where(Listing.id == first.id).values(search_revision=2)
            )
            await conn.execute(
                update(Listing).where(Listing.id == second.id).values(status="sold")
            )
        self.assertEqual(await results(), [])
        async with self.engine.begin() as conn:
            await conn.execute(
                update(Listing)
                .where(Listing.id == second.id)
                .values(status="available")
            )
            await conn.execute(
                update(User)
                .where(User.id == second.publisher_id)
                .values(status="banned")
            )
        self.assertEqual(await results(), [])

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
