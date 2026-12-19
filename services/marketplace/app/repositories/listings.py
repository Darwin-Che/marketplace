"""PostgreSQL listing reads, creation, and mapping to API responses."""

import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.asset import Asset
from app.models.listing import Listing
from app.models.listing_creation import ListingCreation
from app.models.listing_image import ListingImage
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


class IdempotencyConflict(Exception):
    """The same publisher reused a key with different listing details."""


class InvalidAssets(Exception):
    """Selected images are not ready, owned, or eligible for attachment."""


def creation_hash(data: CreateListing) -> str:
    payload = data.model_dump(mode="json")
    # Preserve fingerprints for text-only listings created before images existed.
    if not data.image_ids:
        payload.pop("image_ids")
    payload["price"] = format(data.price, ".2f")
    payload["logistics"] = sorted(
        payload["logistics"], key=lambda option: option["method"]
    )
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


async def create_listing(
    session: AsyncSession, data: CreateListing, publisher: User, idempotency_key: UUID
) -> ListingResponse | None:
    """Reserve a key, save the listing, and record its response in one transaction."""
    identity = {"publisher_id": publisher.id, "idempotency_key": idempotency_key}
    request_hash = creation_hash(data)
    # A concurrent duplicate waits on this primary key until the first transaction
    # commits or rolls back. A rollback releases the key for the waiting request.
    reserved = await session.scalar(
        insert(ListingCreation)
        .values(**identity, request_hash=request_hash)
        .on_conflict_do_nothing()
        .returning(ListingCreation.idempotency_key)
    )
    if reserved is None:
        previous = await session.get(ListingCreation, (publisher.id, idempotency_key))
        if previous.request_hash != request_hash:
            raise IdempotencyConflict()
        return ListingResponse.model_validate(previous.response)

    region = await session.get(Region, data.region_id)
    if region is None:
        return None
    assets = {}
    if data.image_ids:
        rows = (
            await session.scalars(
                select(Asset)
                .where(
                    Asset.id.in_(data.image_ids),
                    Asset.owner_id == publisher.id,
                )
                .order_by(Asset.id)
                .with_for_update()
            )
        ).all()
        if len(rows) != len(data.image_ids) or any(
            asset.status != "ready" or asset.expires_at <= datetime.now(timezone.utc)
            for asset in rows
        ):
            raise InvalidAssets()
        assets = {asset.id: asset for asset in rows}
    listing = Listing(
        title=data.title,
        description=data.description,
        price=data.price,
        quantity=data.quantity,
        status=data.status,
        publisher=publisher,
        region=region,
        images=[
            ListingImage(asset_id=asset_id, url=assets[asset_id].url, position=position)
            for position, asset_id in enumerate(data.image_ids)
        ],
        logistics=[
            ListingLogistics(**option.model_dump()) for option in data.logistics
        ],
    )
    session.add(listing)
    await session.flush()
    for asset in assets.values():
        asset.status = "attached"
        asset.listing_id = listing.id
    response = listing_response(listing)
    await session.execute(
        update(ListingCreation)
        .where(
            ListingCreation.publisher_id == publisher.id,
            ListingCreation.idempotency_key == idempotency_key,
        )
        .values(response=response.model_dump(mode="json"))
    )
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


async def list_published_listings(
    session: AsyncSession, publisher_id: UUID, limit: int, offset: int
) -> ListingsResponse:
    """Return the current publisher's available listings, newest first."""
    filters = (Listing.publisher_id == publisher_id, Listing.status == "available")
    total = await session.scalar(
        select(func.count()).select_from(Listing).where(*filters)
    )
    listings = (
        await session.scalars(
            select(Listing)
            .where(*filters)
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
