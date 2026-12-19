"""Direct upload reservations and synchronous, retryable image completion."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select, update

from app.api.auth import CurrentUser, OptionalUser
from app.api.dependencies import Session
from app.asset_storage import (
    GCSStorage,
    UploadMissing,
    get_asset_storage,
    signed_url_cache_seconds,
)
from app.image_processing import InvalidImage
from app.models.asset import Asset
from app.models.listing import Listing
from app.models.user import User
from app.schemas.asset import CreateAsset, ReadyAsset, UploadTicket

router = APIRouter(prefix="/assets", tags=["assets"])
Storage = Annotated[GCSStorage, Depends(get_asset_storage)]
logger = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


@router.post("", response_model=UploadTicket, status_code=201)
async def create_asset(
    body: CreateAsset, user: CurrentUser, session: Session, storage: Storage
):
    # Serialize reservations per owner to enforce the outstanding-upload quota.
    await session.scalar(select(User).where(User.id == user.id).with_for_update())
    asset = await session.scalar(
        select(Asset).where(
            Asset.owner_id == user.id, Asset.upload_id == body.upload_id
        )
    )
    if asset is None:
        outstanding = await session.scalar(
            select(func.count())
            .select_from(Asset)
            .where(
                Asset.owner_id == user.id,
                Asset.status.in_(["pending", "processing", "ready"]),
                Asset.expires_at > now(),
            )
        )
        if outstanding >= 20:
            raise HTTPException(
                status_code=429,
                detail="Too many pending images. Publish your current listing or wait for old uploads to expire.",
            )
        asset_id = uuid4()
        asset = Asset(
            id=asset_id,
            owner_id=user.id,
            upload_id=body.upload_id,
            status="pending",
            expected_size=body.size,
            raw_key=f"raw/{user.id}/{asset_id}",
            expires_at=now() + timedelta(hours=24),
        )
        session.add(asset)
        await session.flush()
    elif asset.expected_size != body.size:
        raise HTTPException(
            status_code=409, detail="This upload ID was used for a different file."
        )
    if asset.status not in ("pending", "ready") or asset.expires_at <= now():
        raise HTTPException(
            status_code=409,
            detail="This upload is no longer available. Remove it and select the image again.",
        )
    asset_id, raw_key, expires_at, status = (
        asset.id,
        asset.raw_key,
        asset.expires_at,
        asset.status,
    )
    await session.commit()
    try:
        url, headers = (
            (None, {})
            if status == "ready"
            else await run_in_threadpool(storage.upload_ticket, raw_key)
        )
    except Exception:
        logger.exception("Could not sign image upload")
        raise HTTPException(
            status_code=503, detail="Image upload is unavailable. Please retry."
        ) from None
    return UploadTicket(
        id=asset_id,
        upload_url=url,
        headers=headers,
        expires_at=expires_at,
        status=status,
    )


@router.post("/{asset_id}/complete", response_model=ReadyAsset)
async def complete_asset(
    asset_id: UUID, user: CurrentUser, session: Session, storage: Storage
):
    asset = await session.scalar(
        select(Asset)
        .where(Asset.id == asset_id, Asset.owner_id == user.id)
        .with_for_update()
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Image not found.")
    if asset.status == "attached" or (
        asset.status == "ready" and asset.expires_at > now()
    ):
        return ReadyAsset(id=asset.id, url=asset.url)
    if asset.expires_at <= now() or asset.status in ("failed", "deleting"):
        raise HTTPException(
            status_code=422,
            detail="This image is invalid or expired. Remove it and select a new image.",
        )
    if asset.status == "processing" and asset.processing_until > now():
        raise HTTPException(
            status_code=409,
            detail="This image is already processing. Please retry shortly.",
        )
    token = uuid4()
    asset.status, asset.processing_token = "processing", token
    asset.processing_until = now() + timedelta(minutes=2)
    raw_key = asset.raw_key
    processed_key = f"images/{asset.id}.webp"
    expected_size = asset.expected_size
    # Do not hold database locks while downloading, decoding, or writing GCS objects.
    await session.commit()
    try:
        raw_generation, processed_generation = await run_in_threadpool(
            storage.process, raw_key, processed_key, expected_size
        )
    except Exception as error:
        invalid = isinstance(error, InvalidImage)
        await session.execute(
            update(Asset)
            .where(Asset.id == asset_id, Asset.processing_token == token)
            .values(
                status="failed" if invalid else "pending",
                processing_token=None,
                processing_until=None,
            )
        )
        await session.commit()
        if invalid:
            raise HTTPException(status_code=422, detail=str(error)) from None
        if isinstance(error, UploadMissing):
            raise HTTPException(
                status_code=409,
                detail="The image has not finished uploading. Please retry.",
            ) from None
        logger.exception("Image completion failed")
        raise HTTPException(
            status_code=503, detail="Image processing is unavailable. Please retry."
        ) from None
    # A conditional update prevents an expired processing attempt from winning later.
    finished = await session.scalar(
        update(Asset)
        .where(
            Asset.id == asset_id,
            Asset.processing_token == token,
            Asset.status == "processing",
            Asset.expires_at > now(),
        )
        .values(
            status="ready",
            raw_generation=raw_generation,
            processed_generation=processed_generation,
            processed_key=processed_key,
            processing_token=None,
            processing_until=None,
        )
        .returning(Asset.id)
    )
    if finished is None:
        raise HTTPException(
            status_code=409, detail="Image processing expired. Please retry."
        )
    await session.commit()
    return ReadyAsset(id=asset_id, url=f"/api/assets/{asset_id}/image")


@router.get("/{asset_id}/image", response_class=RedirectResponse)
async def asset_image(
    asset_id: UUID, user: OptionalUser, session: Session, storage: Storage
):
    asset = await session.get(Asset, asset_id)
    if asset is None or asset.status not in ("ready", "attached"):
        raise HTTPException(status_code=404, detail="Image not found.")
    owner = user is not None and asset.owner_id == user.id
    public = asset.listing_id and await session.scalar(
        select(Listing.id).where(
            Listing.id == asset.listing_id, Listing.status == "available"
        )
    )
    if not owner and not public:
        raise HTTPException(status_code=404, detail="Image not found.")
    if asset.status == "ready" and asset.expires_at <= now():
        raise HTTPException(status_code=404, detail="Image expired.")
    try:
        url = await run_in_threadpool(
            storage.image_url, asset.processed_key, asset.processed_generation
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Image unavailable.") from None
    cache_seconds = signed_url_cache_seconds(url, now())
    if asset.status == "ready":
        cache_seconds = min(
            cache_seconds, max(0, int((asset.expires_at - now()).total_seconds()))
        )
    return RedirectResponse(
        url,
        status_code=307,
        headers={
            "Cache-Control": f"private, max-age={cache_seconds}"
            if cache_seconds
            else "private, no-store",
            "Vary": "Cookie, Authorization",
        },
    )
