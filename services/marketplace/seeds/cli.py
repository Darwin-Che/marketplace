"""Command-line plumbing for JSON fixture imports."""

import argparse
import asyncio
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.db.session import create_database_engine


@dataclass
class ImportResult:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0


async def run_import(fixtures, importer):
    engine = create_database_engine()
    try:
        return await importer(engine, fixtures)
    finally:
        await engine.dispose()


def run_cli(name, default_source: Path, loader, importer):
    parser = argparse.ArgumentParser(description=f"Import {name} JSON fixtures.")
    parser.add_argument(
        "--source",
        type=Path,
        default=default_source,
        help="A JSON file or a directory to search recursively",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate files without connecting to PostgreSQL; database references are checked during import",
    )
    args = parser.parse_args()
    try:
        fixtures = loader(args.source)
        if args.dry_run:
            print(f"Validated {len(fixtures)} {name} fixtures; no database changes.")
            return
        result = asyncio.run(run_import(fixtures, importer))
    except (OSError, ValueError, SQLAlchemyError) as error:
        detail = getattr(error, "orig", error)
        parser.exit(1, f"{name.capitalize()} seed failed: {detail}\n")
    print(
        f"{name.capitalize()}: inserted {result.inserted}; updated {result.updated}; unchanged {result.unchanged}."
    )
