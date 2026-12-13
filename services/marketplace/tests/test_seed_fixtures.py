import copy
import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import insert, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import create_database_engine, database_url
from app.models.listing import Listing
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from app.models.user import User
from seeds.fixtures import Fixture
from seeds.listings import read_listings, seed_listings
from seeds.users import read_users, seed_users

BACKEND_DIR = Path(__file__).resolve().parents[1]
USER_SOURCE = BACKEND_DIR / "seeds/data/users"
LISTING_SOURCE = BACKEND_DIR / "seeds/data/listings"
EXAMPLE_PATH = LISTING_SOURCE / "emma-wilson/reading-chair.json"


def listing_json():
    return json.loads(EXAMPLE_PATH.read_text())


class FixtureValidationTests(unittest.TestCase):
    def test_bundled_fixtures_and_publisher_ids(self):
        users = read_users(USER_SOURCE)
        listings = read_listings(LISTING_SOURCE)
        self.assertEqual(len(users), 6)
        self.assertEqual(len(listings), 36)
        ids = {fixture.data.id for fixture in users}
        self.assertTrue(all(fixture.data.publisher_id in ids for fixture in listings))
        self.assertTrue(
            all(fixture.data.id.version == 4 for fixture in users + listings)
        )

    def test_users_reject_duplicate_ids_and_usernames(self):
        with TemporaryDirectory() as directory:
            source = Path(directory)
            first = {"id": str(uuid4()), "username": "emma"}
            (source / "first.json").write_text(json.dumps(first))
            for second in (first, {"id": str(uuid4()), "username": "emma"}):
                with self.subTest(second=second):
                    (source / "second.json").write_text(json.dumps(second))
                    with self.assertRaisesRegex(ValueError, "second.json.*duplicate"):
                        read_users(source)

    def test_invalid_users_include_source_path(self):
        for changes in (
            {"id": "invalid"},
            {"username": " "},
            {"email": "unsupported@example.com"},
            {"id": "00000000-0000-1000-8000-000000000000"},
        ):
            with self.subTest(changes=changes), TemporaryDirectory() as directory:
                source = Path(directory) / "user.json"
                source.write_text(
                    json.dumps({"id": str(uuid4()), "username": "emma"} | changes)
                )
                with self.assertRaisesRegex(ValueError, "user.json"):
                    read_users(source)

    def test_invalid_listing_fields_are_rejected_before_import(self):
        changes = [
            {"price": -1},
            {"price": 1.001},
            {"price": float("inf")},
            {"quantity": 0},
            {"quantity": True},
            {"title": "x" * 31},
            {"status": "invalid"},
            {"publisher_id": "invalid"},
            {"region": {"state_code": "MA", "city": "Boston", "postal_code": 2108}},
            {"images": []},
            {"images": [{"url": "file:///image.jpg", "position": 0}]},
            {"images": [{"url": "https://example.com/image.jpg", "position": -1}]},
            {
                "images": [
                    {"url": "https://example.com/a.jpg", "position": 0},
                    {"url": "https://example.com/b.jpg", "position": 0},
                ]
            },
            {"logistics": []},
            {"logistics": [{"method": "pickup", "max_distance_km": 1}]},
            {"logistics": [{"method": "delivery", "max_distance_km": None}]},
            {"logistics": [{"method": "delivery", "max_distance_km": True}]},
            {"logistics": [{"method": "delivery", "max_distance_km": float("inf")}]},
            {"logistics": [{"method": "pickup", "max_distance_km": None}] * 2},
            {"created_at": "2026-12-12T12:00:00"},
            {"updated_at": "2000-01-01T00:00:00Z"},
        ]
        for change in changes:
            with self.subTest(change=change), TemporaryDirectory() as directory:
                source = Path(directory) / "invalid-listing.json"
                source.write_text(json.dumps(listing_json() | change))
                with self.assertRaisesRegex(ValueError, "invalid-listing.json"):
                    read_listings(source)

    def test_recursive_listing_discovery_and_duplicate_ids(self):
        with TemporaryDirectory() as directory:
            source = Path(directory)
            (source / "sender").mkdir()
            first = source / "sender/first.json"
            first.write_text(json.dumps(listing_json()))
            self.assertEqual(len(read_listings(source)), 1)
            (source / "second.json").write_text(first.read_text())
            with self.assertRaisesRegex(ValueError, "duplicate id"):
                read_listings(source)

    def test_empty_missing_and_malformed_sources_fail(self):
        for loader in (read_users, read_listings):
            with self.subTest(loader=loader), TemporaryDirectory() as directory:
                source = Path(directory)
                with self.assertRaisesRegex(ValueError, "no JSON fixtures"):
                    loader(source)
                with self.assertRaisesRegex(ValueError, "does not exist"):
                    loader(source / "missing")
                bad = source / "bad.json"
                bad.write_text("{broken")
                with self.assertRaisesRegex(ValueError, "bad.json"):
                    loader(bad)

    def test_cli_dry_runs_and_invalid_input_need_no_database(self):
        environment = dict(os.environ)
        environment.pop("PGPASSWORD", None)
        for module, count in (("users", 6), ("listings", 36)):
            with self.subTest(module=module):
                result = subprocess.run(
                    [sys.executable, "-m", "seeds." + module, "--dry-run"],
                    cwd=BACKEND_DIR,
                    env=environment,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"Validated {count}", result.stdout)
                self.assertIn("no database changes", result.stdout)
                with TemporaryDirectory() as directory:
                    bad = Path(directory) / "bad.json"
                    bad.write_text("{broken")
                    result = subprocess.run(
                        [sys.executable, "-m", "seeds." + module, "--source", str(bad)],
                        cwd=BACKEND_DIR,
                        env=environment,
                        capture_output=True,
                        text=True,
                    )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("bad.json", result.stderr)
                self.assertNotIn("PGPASSWORD", result.stderr)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test user and listing imports against PostgreSQL",
)
class FixtureImportDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = "test_seed_fixtures_" + uuid4().hex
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
        self.users = read_users(USER_SOURCE)
        self.listings = read_listings(LISTING_SOURCE)

    async def drop_schema(self):
        async with self.admin.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def prepare_references(self):
        await seed_users(self.engine, self.users)
        keys = {
            (
                item.data.region.state_code,
                item.data.region.city,
                item.data.region.postal_code,
            )
            for item in self.listings
        }
        async with self.engine.begin() as connection:
            await connection.execute(
                insert(Region),
                [
                    {"state_code": state, "city": city, "postal_code": postal}
                    for state, city, postal in keys
                ],
            )

    async def rows(self, model):
        async with self.engine.connect() as connection:
            result = await connection.execute(
                select(model.__table__).order_by(model.id)
            )
            return [dict(row) for row in result.mappings()]

    async def test_full_import_and_reruns_preserve_every_row(self):
        await self.prepare_references()
        result = await seed_listings(self.engine, self.listings)
        self.assertEqual(
            (result.inserted, result.updated, result.unchanged), (36, 0, 0)
        )
        models = (User, Region, Listing, ListingImage, ListingLogistics)
        before = {model: await self.rows(model) for model in models}
        self.assertEqual([len(before[model]) for model in models], [6, 12, 36, 36, 72])
        self.assertTrue(
            all(row["id"].version == 4 for model in models for row in before[model])
        )
        user_result = await seed_users(self.engine, self.users)
        listing_result = await seed_listings(self.engine, self.listings)
        self.assertEqual(
            (user_result.inserted, user_result.updated, user_result.unchanged),
            (0, 0, 6),
        )
        self.assertEqual(
            (listing_result.inserted, listing_result.updated, listing_result.unchanged),
            (0, 0, 36),
        )
        for model in models:
            self.assertEqual(await self.rows(model), before[model])

    async def test_fixture_edits_sync_children_and_preserve_remaining_ids(self):
        await self.prepare_references()
        original = copy.deepcopy(
            next(item for item in self.listings if item.path == EXAMPLE_PATH)
        )
        original.data.images.append(
            original.data.images[0].model_copy(update={"position": 1})
        )
        option_model = type(original.data.logistics[0])
        original.data.logistics.extend(
            [
                option_model(method="delivery", max_distance_km=10),
                option_model(method="dropoff", max_distance_km=5),
            ]
        )
        await seed_listings(self.engine, [original])
        old_images = {row["position"]: row for row in await self.rows(ListingImage)}
        old_options = {row["method"]: row for row in await self.rows(ListingLogistics)}
        changed = copy.deepcopy(original)
        changed.data.title = "Updated reading chair"
        changed.data.price = changed.data.price + 1
        changed.data.region.postal_code = None
        changed.data.images = [
            changed.data.images[0].model_copy(
                update={"url": "https://example.com/updated.jpg"}
            ),
            changed.data.images[0].model_copy(update={"position": 2}),
        ]
        changed.data.logistics = [
            option for option in changed.data.logistics if option.method != "dropoff"
        ]
        next(
            option for option in changed.data.logistics if option.method == "delivery"
        ).max_distance_km = 15
        result = await seed_listings(self.engine, [changed])
        self.assertEqual((result.inserted, result.updated), (0, 1))
        images = {row["position"]: row for row in await self.rows(ListingImage)}
        options = {row["method"]: row for row in await self.rows(ListingLogistics)}
        self.assertEqual(set(images), {0, 2})
        self.assertEqual(images[0]["id"], old_images[0]["id"])
        self.assertEqual(images[0]["url"], "https://example.com/updated.jpg")
        self.assertEqual(set(options), {"pickup", "delivery"})
        self.assertEqual(options["delivery"]["id"], old_options["delivery"]["id"])
        self.assertEqual(options["delivery"]["max_distance_km"], 15)
        listing = (await self.rows(Listing))[0]
        self.assertEqual(listing["id"], original.data.id)
        self.assertEqual(listing["created_at"], original.data.created_at)
        self.assertEqual(listing["updated_at"], original.data.updated_at)
        region = next(
            row for row in await self.rows(Region) if row["id"] == listing["region_id"]
        )
        self.assertIsNone(region["postal_code"])
        self.assertEqual((await seed_listings(self.engine, [changed])).unchanged, 1)

    async def test_username_edits_preserve_id_and_created_at(self):
        await seed_users(self.engine, self.users)
        before = {row["id"]: row for row in await self.rows(User)}
        fixture = copy.deepcopy(self.users[0])
        old_time = datetime(2000, 1, 1, tzinfo=timezone.utc)
        async with self.engine.begin() as connection:
            await connection.execute(
                text("UPDATE users SET updated_at = :old_time WHERE id = :id"),
                {"old_time": old_time, "id": fixture.data.id},
            )
        fixture.data.username += "_updated"
        result = await seed_users(self.engine, [fixture])
        self.assertEqual(result.updated, 1)
        after = next(
            row for row in await self.rows(User) if row["id"] == fixture.data.id
        )
        self.assertEqual(after["username"], fixture.data.username)
        self.assertEqual(after["created_at"], before[fixture.data.id]["created_at"])
        self.assertGreater(after["updated_at"], old_time)

    async def test_username_conflict_does_not_reassign_existing_identity(self):
        owner = uuid4()
        async with self.engine.begin() as connection:
            await connection.execute(
                insert(User).values(id=owner, username=self.users[0].data.username)
            )
        with self.assertRaisesRegex(ValueError, "belongs to another user ID"):
            await seed_users(self.engine, self.users)
        self.assertEqual([row["id"] for row in await self.rows(User)], [owner])

    async def test_unknown_references_fail_without_partial_listings(self):
        await self.prepare_references()
        for missing in ("publisher", "region"):
            with self.subTest(missing=missing):
                invalid = copy.deepcopy(self.listings[1].data)
                if missing == "publisher":
                    invalid.publisher_id = uuid4()
                else:
                    invalid.region.city = "Missing city"
                fixture = Fixture(Path("unknown-reference.json"), invalid)
                with self.assertRaisesRegex(
                    ValueError, f"unknown-reference.json.*{missing}"
                ):
                    await seed_listings(self.engine, [self.listings[0], fixture])
                self.assertEqual(await self.rows(Listing), [])
                self.assertEqual(await self.rows(ListingImage), [])
                self.assertEqual(await self.rows(ListingLogistics), [])

    async def test_child_insert_failure_rolls_back_listing_and_other_children(self):
        await self.prepare_references()
        fixture = next(
            item
            for item in self.listings
            if any(option.method == "delivery" for option in item.data.logistics)
        )
        async with self.engine.begin() as connection:
            await connection.execute(
                text("""
                CREATE FUNCTION fail_logistics_seed() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN RAISE EXCEPTION 'test child failure'; END $$
            """)
            )
            await connection.execute(
                text(
                    "CREATE TRIGGER fail_logistics_seed BEFORE INSERT ON listing_logistics FOR EACH ROW EXECUTE FUNCTION fail_logistics_seed()"
                )
            )
        with self.assertRaisesRegex(DBAPIError, "test child failure"):
            await seed_listings(self.engine, [fixture])
        for model in (Listing, ListingImage, ListingLogistics):
            self.assertEqual(await self.rows(model), [])
