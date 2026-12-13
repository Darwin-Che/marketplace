"""Public profile endpoints: what anyone can see about a user and their listings."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.api.dependencies import Session
from app.models.user import User
from app.repositories.listings import list_available_listings_by_publisher
from app.repositories.users import find_user, public_profile
from app.schemas.listing import ListingsResponse
from app.schemas.user import PublicProfile

router = APIRouter(prefix="/users", tags=["users"])

USER_NOT_FOUND = {404: {"description": "User not found"}}


async def find_public_user(session: Session, user_id: str) -> User:
    """Return the user, or reply 404 for missing and banned users alike."""
    try:
        parsed_id = UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="User not found") from None
    user = await find_user(session, parsed_id)
    if user is None or user.status == "banned":
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/{user_id}", response_model=PublicProfile, responses=USER_NOT_FOUND)
async def get_public_profile(user_id: str, session: Session) -> PublicProfile:
    """Return a user's public profile. No sign-in needed."""
    return public_profile(await find_public_user(session, user_id))


@router.get(
    "/{user_id}/listings", response_model=ListingsResponse, responses=USER_NOT_FOUND
)
async def get_user_listings(
    user_id: str,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListingsResponse:
    """Return a user's available listings, newest first."""
    user = await find_public_user(session, user_id)
    return await list_available_listings_by_publisher(session, user.id, limit, offset)
