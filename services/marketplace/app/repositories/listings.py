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
from app.schemas.listing import (
    CreateListing,
    EditableListing,
    ListingsResponse,
    UpdateListing,
)
from app.schemas.listing import Listing as ListingResponse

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


async def list_published_listings(
    session: AsyncSession, publisher_id: UUID, limit: int, offset: int
) -> ListingsResponse:
    """Return all of the current publisher's listings, newest first."""
    filters = (Listing.publisher_id == publisher_id,)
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


def editable_response(listing: Listing) -> EditableListing:
    return EditableListing(
        **listing_response(listing).model_dump(),
        image_ids=[image.id for image in listing.images],
    )


async def find_owned_listing(
    session: AsyncSession, listing_id: UUID, publisher_id: UUID
) -> EditableListing | None:
    listing = await session.scalar(
        select(Listing)
        .where(Listing.id == listing_id, Listing.publisher_id == publisher_id)
        .options(*RELATIONSHIPS)
    )
    return editable_response(listing) if listing is not None else None


class InvalidRegion(Exception):
    """The selected region does not exist."""


async def update_listing(
    session: AsyncSession, listing_id: UUID, publisher_id: UUID, data: UpdateListing
) -> EditableListing | None:
    """Replace editable fields atomically without changing the publication date."""
    listing = await session.scalar(
        select(Listing)
        .where(Listing.id == listing_id, Listing.publisher_id == publisher_id)
        .options(*RELATIONSHIPS)
        .with_for_update(of=Listing)
    )
    if listing is None:
        return None
    region = await session.get(Region, data.region_id)
    if region is None:
        raise InvalidRegion()

    existing = {image.id: image for image in listing.images}
    by_asset = {image.asset_id: image for image in listing.images if image.asset_id}
    new_ids = set(data.image_ids) - existing.keys() - by_asset.keys()
    assets = {}
    if new_ids:
        rows = (
            await session.scalars(
                select(Asset)
                .where(Asset.id.in_(new_ids), Asset.owner_id == publisher_id)
                .order_by(Asset.id)
                .with_for_update()
            )
        ).all()
        if len(rows) != len(new_ids) or any(
            asset.status != "ready" or asset.expires_at <= datetime.now(timezone.utc)
            for asset in rows
        ):
            raise InvalidAssets()
        assets = {asset.id: asset for asset in rows}

    images = []
    for position, image_id in enumerate(data.image_ids):
        old = existing.get(image_id) or by_asset.get(image_id)
        if old is not None:
            images.append(
                ListingImage(
                    id=old.id, asset_id=old.asset_id, url=old.url, position=position
                )
            )
        else:
            images.append(
                ListingImage(
                    asset_id=image_id, url=assets[image_id].url, position=position
                )
            )
    # Reject aliases selecting the same image by both its row ID and upload ID.
    image_keys = [image.asset_id or image.id for image in images]
    if len(set(image_keys)) != len(image_keys):
        raise InvalidAssets()
    retained_assets = {image.asset_id for image in images if image.asset_id}
    removed_assets = set(by_asset) - retained_assets
    if removed_assets:
        await session.execute(
            update(Asset)
            .where(Asset.id.in_(removed_assets))
            .values(listing_id=None, status="deleting")
        )
    # Delete before inserting to avoid unique position/method conflicts on reorder.
    listing.images.clear()
    listing.logistics.clear()
    await session.flush()
    listing.images = images
    listing.logistics = [
        ListingLogistics(**option.model_dump()) for option in data.logistics
    ]
    listing.title = data.title
    listing.description = data.description
    listing.price = data.price
    listing.quantity = data.quantity
    listing.status = data.status
    listing.region = region
    listing.updated_at = datetime.now(timezone.utc)
    for asset in assets.values():
        asset.status = "attached"
        asset.listing_id = listing.id
    await session.flush()
    response = editable_response(listing)
    await session.commit()
    return response
