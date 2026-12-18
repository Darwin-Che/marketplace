"""PostgreSQL listing reads, creation, and mapping to API responses."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.listing import Listing
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from app.models.user import User
from app.schemas.listing import CreateListing, ListingsResponse
from app.schemas.listing import Listing as ListingResponse

RELATIONSHIPS = (
    joinedload(Listing.publisher),
    joinedload(Listing.region),
    selectinload(Listing.images),
    selectinload(Listing.logistics),
)


async def create_listing(
    session: AsyncSession, data: CreateListing, publisher: User
) -> ListingResponse | None:
    """Persist a listing and its logistics together; None means an unknown region."""
    region = await session.get(Region, data.region_id)
    if region is None:
        return None
    listing = Listing(
        title=data.title,
        description=data.description,
        price=data.price,
        quantity=data.quantity,
        status=data.status,
        publisher=publisher,
        region=region,
        images=[],
        logistics=[
            ListingLogistics(**option.model_dump()) for option in data.logistics
        ],
    )
    session.add(listing)
    await session.flush()
    response = listing_response(listing)
    await session.commit()
    return response


def listing_response(listing: Listing) -> ListingResponse:
    return ListingResponse(
        id=str(listing.id),
        status=listing.status,
        title=listing.title,
        description=listing.description,
        publisher={"id": str(listing.publisher.id), "name": listing.publisher.username},
        cover_image=listing.cover_image or "",
        images=[image.url for image in listing.images],
        price=float(listing.price),
        quantity=listing.quantity,
        logistics=[
            {"method": option.method, "max_distance_km": option.max_distance_km}
            for option in listing.logistics
        ],
        region={
            "id": str(listing.region.id),
            "label": listing.region.label,
            "city": listing.region.city,
            "state_code": listing.region.state_code,
            "postal_code": listing.region.postal_code,
        },
        created_at=listing.created_at,
        updated_at=listing.updated_at,
    )


async def list_available_listings(
    session: AsyncSession, limit: int, offset: int
) -> ListingsResponse:
    total = await session.scalar(
        select(func.count()).select_from(Listing).where(Listing.status == "available")
    )
    listings = (
        await session.scalars(
            select(Listing)
            .where(Listing.status == "available")
            .options(*RELATIONSHIPS)
            .order_by(Listing.created_at.desc(), Listing.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return ListingsResponse(
        items=[listing_response(listing) for listing in listings],
        total=total,
        limit=limit,
        offset=offset,
    )


async def find_available_listing(
    session: AsyncSession, listing_id: UUID
) -> ListingResponse | None:
    listing = await session.scalar(
        select(Listing)
        .where(Listing.id == listing_id, Listing.status == "available")
        .options(*RELATIONSHIPS)
    )
    return listing_response(listing) if listing is not None else None
