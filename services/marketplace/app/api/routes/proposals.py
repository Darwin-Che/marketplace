"""Authenticated proposal lists, and buyer creation and withdrawal endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Response

from app.api.auth import CurrentUser
from app.api.dependencies import Session
from app.repositories.proposals import (
    OwnListing,
    ProposalConflict,
    ProposalNotFound,
    UnsupportedLogistics,
    create_proposal,
    list_listing_proposals,
    withdraw_proposal,
)
from app.schemas.proposal import (
    CreateProposal,
    ProposalResponse,
    ProposalsResponse,
)

router = APIRouter(prefix="/proposals", tags=["proposals"])


def action_error(error: Exception) -> HTTPException:
    if isinstance(error, ProposalNotFound):
        return HTTPException(404, "Listing or proposal not found.")
    if isinstance(error, OwnListing):
        return HTTPException(403, "You cannot make a proposal on your own listing.")
    if isinstance(error, UnsupportedLogistics):
        return HTTPException(
            422,
            [
                {
                    "loc": ["body", "logistic_method"],
                    "msg": "Choose a method offered by the seller.",
                    "type": "value_error",
                }
            ],
        )
    return HTTPException(409, str(error))


@router.get("", response_model=ProposalsResponse)
async def get_listing_proposals(
    listing: UUID,
    user: CurrentUser,
    session: Session,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProposalsResponse:
    """The seller sees every proposal on the listing; a buyer sees only their own."""
    response.headers["Cache-Control"] = "private, no-store"
    return await list_listing_proposals(session, listing, user.id, limit, offset)


@router.post("", response_model=ProposalResponse, status_code=201)
async def post_proposal(
    body: CreateProposal,
    user: CurrentUser,
    session: Session,
    response: Response,
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> ProposalResponse:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await create_proposal(session, body, user.id, idempotency_key)
    except (
        ProposalNotFound,
        OwnListing,
        UnsupportedLogistics,
        ProposalConflict,
    ) as error:
        raise action_error(error) from None


@router.post("/{proposal_id}/withdraw", response_model=ProposalResponse)
async def post_withdraw_proposal(
    proposal_id: UUID, user: CurrentUser, session: Session, response: Response
) -> ProposalResponse:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await withdraw_proposal(session, proposal_id, user.id)
    except (ProposalNotFound, ProposalConflict) as error:
        raise action_error(error) from None
