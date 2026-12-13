"""Public listing collection and detail endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.api.dependencies import Session
from app.repositories.listings import find_available_listing, list_available_listings
from app.schemas.listing import Listing, ListingsResponse

router = APIRouter(prefix="/listings", tags=["listings"])


@router.get("", response_model=ListingsResponse)
async def get_listings(
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListingsResponse:
    """Return available PostgreSQL listings, newest first. Keyword search is deferred."""
    return await list_available_listings(session, limit, offset)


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
