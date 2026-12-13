"""Import GeoNames US postal regions and derive city-only regions.

Run `python -m seeds.regions --dry-run` to validate the packaged data without
connecting to PostgreSQL, or omit --dry-run to insert missing regions.
"""

import argparse
import asyncio
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, TextIO

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.session import create_database_engine
from app.models.region import Region

DEFAULT_SOURCE = Path(__file__).with_name("data") / "US.txt"
BATCH_SIZE = 1000


class RegionKey(NamedTuple):
    state_code: str
    city: str
    postal_code: str | None


@dataclass(frozen=True)
class RegionData:
    rows: tuple[RegionKey, ...]
    source_rows: int
    skipped_missing_state: int
    postal_regions: int
    city_regions: int


@dataclass(frozen=True)
class SeedResult:
    inserted: int
    existing: int


def read_regions(source: TextIO) -> RegionData:
    """Validate before writing; missing-state records are reported and skipped."""
    postal_regions = set()
    cities = set()
    source_rows = 0
    skipped_missing_state = 0
    for line_number, fields in enumerate(csv.reader(source, delimiter="\t"), start=1):
        if not fields or all(not field.strip() for field in fields):
            continue
        source_rows += 1
        if len(fields) != 12:
            raise ValueError(f"Line {line_number}: expected 12 GeoNames columns.")
        country, postal_code, city, _, state_code = (
            field.strip() for field in fields[:5]
        )
        if country != "US":
            raise ValueError(
                f"Line {line_number}: expected country US, got {country!r}."
            )
        if not re.fullmatch(r"[0-9]{5}", postal_code):
            raise ValueError(f"Line {line_number}: expected a five-digit postal code.")
        if not city:
            raise ValueError(f"Line {line_number}: city is required.")
        if not state_code:
            skipped_missing_state += 1
            continue
        if not re.fullmatch(r"[A-Z]{2}", state_code):
            raise ValueError(f"Line {line_number}: expected a two-letter state code.")
        postal_regions.add(RegionKey(state_code, city, postal_code))
        cities.add(RegionKey(state_code, city, None))
    if not postal_regions:
        raise ValueError("No usable US postal records found.")
    rows = tuple(
        sorted(
            postal_regions | cities,
            key=lambda row: (row.state_code, row.city, row.postal_code or ""),
        )
    )
    return RegionData(
        rows=rows,
        source_rows=source_rows,
        skipped_missing_state=skipped_missing_state,
        postal_regions=len(postal_regions),
        city_regions=len(cities),
    )


async def seed_regions(engine: AsyncEngine, data: RegionData) -> SeedResult:
    """Insert missing natural keys atomically without replacing IDs or timestamps."""
    inserted = 0
    async with engine.begin() as connection:
        for start in range(0, len(data.rows), BATCH_SIZE):
            rows = data.rows[start : start + BATCH_SIZE]
            statement = (
                insert(Region)
                .values([row._asdict() for row in rows])
                .on_conflict_do_nothing(constraint="uq_regions_location")
                .returning(Region.id)
            )
            result = await connection.execute(statement)
            inserted += len(result.scalars().all())
    return SeedResult(inserted=inserted, existing=len(data.rows) - inserted)


async def run_seed(data: RegionData) -> SeedResult:
    engine = create_database_engine()
    try:
        return await seed_regions(engine, data)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, default=DEFAULT_SOURCE, help="GeoNames US.txt path"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and summarize without connecting to PostgreSQL",
    )
    args = parser.parse_args()
    try:
        with args.source.open(encoding="utf-8-sig", newline="") as source:
            data = read_regions(source)
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        parser.exit(1, f"Region seed failed: {error}\n")
    print(
        f"Source rows: {data.source_rows}; "
        f"skipped missing state: {data.skipped_missing_state}; "
        f"postal regions: {data.postal_regions}; city-only regions: {data.city_regions}.",
        flush=True,
    )
    if args.dry_run:
        print(f"Dry run: {len(data.rows)} unique regions; no database changes.")
        return
    result = asyncio.run(run_seed(data))
    print(
        f"Inserted: {result.inserted}; existing: {result.existing}; total seed regions: {len(data.rows)}."
    )


if __name__ == "__main__":
    main()
