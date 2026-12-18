"""Public region autocomplete endpoint."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import Session
from app.repositories.regions import search_regions
from app.schemas.listing import Region

router = APIRouter(prefix="/regions", tags=["regions"])


@router.get("", response_model=list[Region])
async def get_regions(
    session: Session,
    input: Annotated[
        str,
        Query(description="Digits for postal codes; text for city/state suggestions"),
    ],
    city: Annotated[str | None, Query(description="Limit to this exact city")] = None,
    state_code: Annotated[
        str | None, Query(description="Limit to this state code")
    ] = None,
) -> list[Region]:
    """Return up to 20 suggestions: ZIP regions for digits, city-only regions for text.

    Text matches city before state, case-insensitively. Ties sort by earlier
    substring position, then city, state, postal code, and ID. Blank input returns [].
    """
    return await search_regions(session, input, city=city, state_code=state_code)
