import json
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query

from listing_models import Listing, ListingsResponse


# Temporary fixtures; replace this data source when PostgreSQL is connected.
MOCK_LISTINGS = tuple(
    Listing.model_validate(item)
    for item in json.loads(
        Path(__file__).with_name("mock_listings.json").read_text(encoding="utf-8")
    )
)


app = FastAPI(
    title="Marketplace API",
    description="The backend service for all Marketplace API endpoints.",
    version="0.1.0",
)


@app.get("/listings", response_model=ListingsResponse, tags=["listings"])
async def get_listings(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListingsResponse:
    """Return available mock listings, newest first. Keyword search is deferred."""
    available = sorted(
        (listing for listing in MOCK_LISTINGS if listing.status == "available"),
        key=lambda listing: (listing.created_at, listing.id),
        reverse=True,
    )
    return ListingsResponse(
        items=available[offset : offset + limit],
        total=len(available),
        limit=limit,
        offset=offset,
    )


@app.get(
    "/listings/{listing_id}",
    response_model=Listing,
    tags=["listings"],
    responses={404: {"description": "Listing not found or unavailable"}},
)
async def get_listing(listing_id: str) -> Listing:
    """Return one available mock listing by its ID."""
    listing = next(
        (
            item
            for item in MOCK_LISTINGS
            if item.id == listing_id and item.status == "available"
        ),
        None,
    )
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing


@app.get("/hello")
async def hello() -> dict[str, str]:
    return {"message": "Hello, world!"}


@app.get("/healthz", include_in_schema=False)
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
