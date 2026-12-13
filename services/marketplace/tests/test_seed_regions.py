import os
import subprocess
import sys
import unittest
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import insert, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import create_database_engine, database_url
from app.models.region import Region
from seeds.regions import RegionKey, read_regions, seed_regions

BACKEND_DIR = Path(__file__).resolve().parents[1]


def postal_row(postal="02108", city="Boston", state="MA", country="US"):
    return "\t".join(
        [
            country,
            postal,
            city,
            "State",
            state,
            "County",
            "001",
            "",
            "",
            "42.36",
            "-71.06",
            "4",
        ]
    )


class RegionSeedParsingTests(unittest.TestCase):
    def test_deduplicates_zip_rows_and_derives_one_city_per_state(self):
        data = read_regions(
            StringIO(
                "\n".join(
                    [
                        postal_row(),
                        postal_row(),
                        postal_row("02109"),
                        postal_row("02201", "Boston", "NY"),
                        postal_row("09001", "APO AA", ""),
                        "",
                    ]
                )
            )
        )
        self.assertEqual(data.source_rows, 5)
        self.assertEqual(data.skipped_missing_state, 1)
        self.assertEqual(data.postal_regions, 3)
        self.assertEqual(data.city_regions, 2)
        self.assertEqual(
            set(data.rows),
            {
                RegionKey("MA", "Boston", "02108"),
                RegionKey("MA", "Boston", "02109"),
                RegionKey("MA", "Boston", None),
                RegionKey("NY", "Boston", "02201"),
                RegionKey("NY", "Boston", None),
            },
        )

    def test_preserves_city_postal_pairs_and_trims_surrounding_whitespace(self):
        data = read_regions(
            StringIO(
                "\n".join(
                    [
                        postal_row(city=" Boston ", state=" MA "),
                        postal_row(city="Beacon Hill"),
                    ]
                )
            )
        )
        self.assertIn(RegionKey("MA", "Boston", "02108"), data.rows)
        self.assertIn(RegionKey("MA", "Beacon Hill", "02108"), data.rows)
        self.assertEqual(data.postal_regions, 2)
        self.assertEqual(data.city_regions, 2)

    def test_invalid_records_fail_with_line_number(self):
        for row in (
            "US\t02108",
            postal_row(postal="2108"),
            postal_row(postal="０２１０８"),
            postal_row(city=""),
            postal_row(state="Massachusetts"),
            postal_row(country="CA"),
        ):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "Line 2:"):
                read_regions(StringIO(postal_row() + "\n" + row))

    def test_empty_or_entirely_skipped_source_is_rejected(self):
        for source in ("", "\n \n", postal_row(state="")):
            with (
                self.subTest(source=source),
                self.assertRaisesRegex(ValueError, "No usable"),
            ):
                read_regions(StringIO(source))

    def test_cli_dry_run_needs_no_database_and_accepts_source_from_another_directory(
        self,
    ):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "postal.txt"
            source.write_text(
                "\ufeff" + postal_row() + "\n" + postal_row(state=""), encoding="utf-8"
            )
            environment = {**os.environ, "PYTHONPATH": str(BACKEND_DIR)}
            environment.pop("PGPASSWORD", None)
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "seeds.regions",
                    "--source",
                    str(source),
                    "--dry-run",
                ],
                cwd=directory,
                env=environment,
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("skipped missing state: 1", result.stdout)
        self.assertIn("postal regions: 1; city-only regions: 1", result.stdout)
        self.assertIn("no database changes", result.stdout)

    def test_cli_rejects_malformed_data_before_connecting(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "invalid.txt"
            source.write_text("US\tbroken", encoding="utf-8")
            environment = {**os.environ}
            environment.pop("PGPASSWORD", None)
            result = subprocess.run(
                [sys.executable, "-m", "seeds.regions", "--source", str(source)],
                cwd=BACKEND_DIR,
                env=environment,
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Line 1: expected 12 GeoNames columns", result.stderr)
        self.assertNotIn("PGPASSWORD", result.stderr)


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1",
    "Set RUN_DATABASE_TESTS=1 to test region seeding against PostgreSQL",
)
class RegionSeedDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = "test_seed_regions_" + uuid4().hex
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

    async def drop_schema(self):
        async with self.admin.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def region_rows(self):
        async with self.engine.connect() as connection:
            result = await connection.execute(
                select(Region.__table__).order_by(Region.id)
            )
            return [dict(row) for row in result.mappings()]

    async def test_reruns_preserve_existing_ids_timestamps_and_city_only_rows(self):
        existing_id = uuid4()
        async with self.engine.begin() as connection:
            await connection.execute(
                insert(Region).values(
                    id=existing_id, city="Boston", state_code="MA", postal_code=None
                )
            )
        data = read_regions(StringIO(postal_row() + "\n" + postal_row("02109")))
        result = await seed_regions(self.engine, data)
        self.assertEqual((result.inserted, result.existing), (2, 1))
        before = await self.region_rows()
        result = await seed_regions(self.engine, data)
        self.assertEqual((result.inserted, result.existing), (0, 3))
        self.assertEqual(await self.region_rows(), before)
        self.assertEqual(
            {row["id"] for row in before if row["postal_code"] is None}, {existing_id}
        )
        self.assertTrue(all(row["id"].version == 4 for row in before))
        extended = read_regions(
            StringIO(
                postal_row() + "\n" + postal_row("02109") + "\n" + postal_row("02110")
            )
        )
        result = await seed_regions(self.engine, extended)
        self.assertEqual((result.inserted, result.existing), (1, 3))

    async def test_null_postal_and_zip_duplicates_are_rejected(self):
        await seed_regions(self.engine, read_regions(StringIO(postal_row())))
        for postal_code in (None, "02108"):
            with (
                self.subTest(postal_code=postal_code),
                self.assertRaises(IntegrityError),
            ):
                async with self.engine.begin() as connection:
                    await connection.execute(
                        insert(Region).values(
                            city="Boston", state_code="MA", postal_code=postal_code
                        )
                    )

    async def test_failed_later_batch_rolls_back_earlier_inserts(self):
        # A schema-local trigger makes the second batch fail without touching public data.
        async with self.engine.begin() as connection:
            await connection.execute(
                text("""
                CREATE FUNCTION fail_seed() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF NEW.postal_code = '02108' THEN
                        RAISE EXCEPTION 'test seed failure';
                    END IF;
                    RETURN NEW;
                END $$
            """)
            )
            await connection.execute(
                text(
                    "CREATE TRIGGER fail_seed BEFORE INSERT ON regions FOR EACH ROW EXECUTE FUNCTION fail_seed()"
                )
            )
        with (
            patch("seeds.regions.BATCH_SIZE", 1),
            self.assertRaisesRegex(DBAPIError, "test seed failure"),
        ):
            await seed_regions(self.engine, read_regions(StringIO(postal_row())))
        self.assertEqual(await self.region_rows(), [])
