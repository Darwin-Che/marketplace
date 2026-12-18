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
    input: Annotated[str, Query(description="City, state name/code, or postal code")],
) -> list[Region]:
    """Return up to 20 substring matches, ranked by postal code, city, then state.

    Matching is case-insensitive. Ties sort by earlier substring position, then
    label alphabetically, then ID. Blank input returns [].
    """
    return await search_regions(session, input)
