"""Public listing reads and authenticated listing creation."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Response

from app.api.auth import CurrentUser
from app.api.dependencies import Session
from app.repositories.listings import (
    IdempotencyConflict,
    InvalidAssets,
    create_listing,
    find_available_listing,
    list_available_listings,
    list_published_listings,
)
from app.schemas.listing import CreateListing, Listing, ListingsResponse

router = APIRouter(prefix="/listings", tags=["listings"])


@router.post(
    "",
    response_model=Listing,
    status_code=201,
    responses={409: {"description": "Idempotency key reused with different details"}},
)
async def post_listing(
    body: CreateListing,
    user: CurrentUser,
    session: Session,
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> Listing:
    """Create a listing owned by the signed-in user, attaching ready images."""
    try:
        listing = await create_listing(session, body, user, idempotency_key)
    except IdempotencyConflict:
        raise HTTPException(
            status_code=409,
            detail="This idempotency key was already used with different listing details.",
        ) from None
    except InvalidAssets:
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "loc": ["body", "image_ids"],
                    "type": "value_error",
                    "msg": "Choose ready, unexpired images uploaded by your account.",
                }
            ],
        ) from None
    if listing is None:
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "loc": ["body", "region_id"],
                    "msg": "Select an existing region from the suggestions.",
                    "type": "value_error",
                }
            ],
        )
    return listing


@router.get("", response_model=ListingsResponse)
async def get_listings(
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListingsResponse:
    """Return available PostgreSQL listings, newest first. Keyword search is deferred."""
    return await list_available_listings(session, limit, offset)


@router.get("/mine", response_model=ListingsResponse)
async def get_my_listings(
    user: CurrentUser,
    session: Session,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListingsResponse:
    """Return only the signed-in publisher's available listings."""
    response.headers["Cache-Control"] = "private, no-store"
    return await list_published_listings(session, user.id, limit, offset)


@router.get(
    "/{listing_id}",
    response_model=Listing,
    responses={404: {"description": "Listing not found or unavailable"}},
)
async def get_listing(listing_id: str, session: Session) -> Listing:
    """Return one available PostgreSQL listing by its UUID."""
    try:
        parsed_id = UUID(listing_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Listing not found") from None
    listing = await find_available_listing(session, parsed_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing
