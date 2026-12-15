"""PostgreSQL listing reads and mapping to the public API response."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.listing import Listing
from app.models.user import User
from app.schemas.listing import Listing as ListingResponse
from app.schemas.listing import ListingsResponse

RELATIONSHIPS = (
    joinedload(Listing.publisher),
    joinedload(Listing.region),
    selectinload(Listing.images),
    selectinload(Listing.logistics),
)

# What the public may see: available listings whose seller is not banned.
PUBLICLY_VISIBLE = (
    Listing.status == "available",
    Listing.publisher.has(User.status != "banned"),
)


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
        select(func.count()).select_from(Listing).where(*PUBLICLY_VISIBLE)
    )
    listings = (
        await session.scalars(
            select(Listing)
            .where(*PUBLICLY_VISIBLE)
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


async def list_available_listings_by_publisher(
    session: AsyncSession, publisher_id: UUID, limit: int, offset: int
) -> ListingsResponse:
    """One user's available listings, in the same order as the main list."""
    mine = (Listing.publisher_id == publisher_id, *PUBLICLY_VISIBLE)
    total = await session.scalar(select(func.count()).select_from(Listing).where(*mine))
    listings = (
        await session.scalars(
            select(Listing)
            .where(*mine)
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
        .where(Listing.id == listing_id, *PUBLICLY_VISIBLE)
        .options(*RELATIONSHIPS)
    )
    return listing_response(listing) if listing is not None else None
