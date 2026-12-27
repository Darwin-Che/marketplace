"""Public listing reads and owner-only listing management."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Response

from app.api.auth import CurrentUser, OptionalUser
from app.api.dependencies import Session
from app.repositories.listings import (
    IdempotencyConflict,
    InvalidAssets,
    InvalidRegion,
    create_listing,
    find_available_listing,
    find_owned_listing,
    list_available_listings,
    list_published_listings,
    update_listing,
)
from app.repositories.search import search_listings, suggest_titles
from app.schemas.listing import (
    CreateListing,
    EditableListing,
    Listing,
    ListingsResponse,
    UpdateListing,
)

router = APIRouter(prefix="/listings", tags=["listings"])
SearchQuery = Annotated[str, Query(min_length=1, max_length=200)]


def clean_query(query: str) -> str:
    query = query.strip()
    if not query or "\x00" in query:
        raise HTTPException(status_code=422, detail="Invalid search query")
    return query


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
    """Return available PostgreSQL listings, newest first."""
    return await list_available_listings(session, limit, offset)


@router.get("/search", response_model=ListingsResponse)
async def get_search_results(
    session: Session,
    query: SearchQuery,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListingsResponse:
    """Rank public matches by BM25 and semantic relevance with keyword fallback."""
    return await search_listings(session, clean_query(query), limit, offset)


@router.get("/suggestions", response_model=list[str])
async def get_suggestions(session: Session, query: SearchQuery) -> list[str]:
    """Suggest up to six public titles, preferring title prefixes to word prefixes."""
    return await suggest_titles(session, clean_query(query))


@router.get("/mine", response_model=ListingsResponse)
async def get_my_listings(
    user: CurrentUser,
    session: Session,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListingsResponse:
    """Return only the signed-in publisher's listings, in every status."""
    response.headers["Cache-Control"] = "private, no-store"
    return await list_published_listings(session, user.id, limit, offset)


@router.get(
    "/{listing_id}",
    response_model=Listing,
    responses={404: {"description": "Listing not found or unavailable"}},
)
async def get_listing(
    listing_id: str, session: Session, user: OptionalUser, response: Response
) -> Listing:
    """Public items are visible to everyone; private items only to their owner."""
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie, Authorization"
    try:
        parsed_id = UUID(listing_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Listing not found") from None
    listing = await find_available_listing(session, parsed_id)
    if listing is None and user is not None:
        listing = await find_owned_listing(session, parsed_id, user.id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing


@router.get("/{listing_id}/edit", response_model=EditableListing)
async def get_listing_for_edit(
    listing_id: UUID, user: CurrentUser, session: Session, response: Response
):
    response.headers["Cache-Control"] = "private, no-store"
    listing = await find_owned_listing(session, listing_id, user.id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing


@router.put("/{listing_id}", response_model=EditableListing)
async def put_listing(
    listing_id: UUID,
    body: UpdateListing,
    user: CurrentUser,
    session: Session,
    response: Response,
):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        listing = await update_listing(session, listing_id, user.id, body)
    except (InvalidAssets, InvalidRegion) as error:
        field = "image_ids" if isinstance(error, InvalidAssets) else "region_id"
        message = (
            "Choose existing listing images or ready, unexpired uploads from your account."
            if field == "image_ids"
            else "Select an existing region from the suggestions."
        )
        raise HTTPException(
            status_code=422,
            detail=[{"loc": ["body", field], "type": "value_error", "msg": message}],
        ) from None
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing
