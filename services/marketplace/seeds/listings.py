"""Import demo listings and children with `python -m seeds.listings`."""

from pathlib import Path

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified

from app.db.session import create_session_factory
from app.models.listing import Listing
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from app.models.user import User
from seeds.cli import ImportResult, run_cli
from seeds.fixtures import Fixture, ListingFixture, read_fixtures

DEFAULT_SOURCE = Path(__file__).with_name("data") / "listings"


def read_listings(source: Path) -> list[Fixture[ListingFixture]]:
    return read_fixtures(source, ListingFixture)


def sync_children(listing: Listing, data: ListingFixture) -> bool:
    """Preserve child IDs for existing image positions and logistics methods."""
    changed = False
    images = {image.position: image for image in listing.images}
    wanted_positions = {image.position for image in data.images}
    for image in list(listing.images):
        if image.position not in wanted_positions:
            listing.images.remove(image)
            changed = True
    for image in data.images:
        existing = images.get(image.position)
        if existing is None:
            listing.images.append(
                ListingImage(position=image.position, url=str(image.url))
            )
            changed = True
        elif existing.url != str(image.url):
            existing.url = str(image.url)
            changed = True
    options = {option.method: option for option in listing.logistics}
    wanted_methods = {option.method for option in data.logistics}
    for option in list(listing.logistics):
        if option.method not in wanted_methods:
            listing.logistics.remove(option)
            changed = True
    for option in data.logistics:
        existing = options.get(option.method)
        if existing is None:
            listing.logistics.append(ListingLogistics(**option.model_dump()))
            changed = True
        elif existing.max_distance_km != option.max_distance_km:
            existing.max_distance_km = option.max_distance_km
            changed = True
    return changed


async def seed_listings(
    engine: AsyncEngine, fixtures: list[Fixture[ListingFixture]]
) -> ImportResult:
    result = ImportResult()
    sessions = create_session_factory(engine)
    async with sessions() as session, session.begin():
        publishers = set(
            (
                await session.scalars(
                    select(User.id).where(
                        User.id.in_({fixture.data.publisher_id for fixture in fixtures})
                    )
                )
            ).all()
        )
        locations = {
            (item.data.region.state_code, item.data.region.city) for item in fixtures
        }
        regions = (
            await session.scalars(
                select(Region).where(
                    tuple_(Region.state_code, Region.city).in_(locations)
                )
            )
        ).all()
        by_location = {
            (region.state_code, region.city, region.postal_code): region.id
            for region in regions
        }
        # Check every reference before modifying any listing or child rows.
        for fixture in fixtures:
            data = fixture.data
            if data.publisher_id not in publishers:
                raise ValueError(
                    f"{fixture.path}: publisher_id {data.publisher_id} not found; run the users seed first."
                )
            region = data.region
            key = (region.state_code, region.city, region.postal_code)
            if key not in by_location:
                raise ValueError(
                    f"{fixture.path}: region {key!r} not found; run the regions seed first."
                )
        existing = (
            await session.scalars(
                select(Listing)
                .where(Listing.id.in_([fixture.data.id for fixture in fixtures]))
                .options(selectinload(Listing.images), selectinload(Listing.logistics))
            )
        ).all()
        by_id = {listing.id: listing for listing in existing}
        for fixture in fixtures:
            data = fixture.data
            values = data.model_dump(exclude={"region", "images", "logistics"})
            values["region_id"] = by_location[
                (data.region.state_code, data.region.city, data.region.postal_code)
            ]
            listing = by_id.get(data.id)
            if listing is None:
                listing = Listing(**values, images=[], logistics=[])
                session.add(listing)
                sync_children(listing, data)
                result.inserted += 1
            else:
                changed = False
                for name, value in values.items():
                    if getattr(listing, name) != value:
                        setattr(listing, name, value)
                        changed = True
                changed = sync_children(listing, data) or changed
                if changed:
                    # Keep the fixture timestamp even when ORM updates other columns.
                    listing.updated_at = data.updated_at
                    flag_modified(listing, "updated_at")
                    result.updated += 1
                else:
                    result.unchanged += 1
    return result


if __name__ == "__main__":
    run_cli("listings", DEFAULT_SOURCE, read_listings, seed_listings)
