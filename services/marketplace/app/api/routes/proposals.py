"""Authenticated proposal reads, and buyer creation and withdrawal endpoints."""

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
    find_proposal,
    list_buyer_proposals,
    list_listing_proposals,
    list_seller_proposals,
    seller_proposal_action,
    withdraw_proposal,
)
from app.schemas.proposal import (
    CreateProposal,
    ProposalDetail,
    ProposalGroupsResponse,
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


# Keep /buyer and /seller above GET /{proposal_id}, which would otherwise read
# these words as proposal IDs.
@router.get("/buyer", response_model=ProposalGroupsResponse)
async def get_buyer_proposals(
    user: CurrentUser,
    session: Session,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProposalGroupsResponse:
    """The signed-in user's own proposals; limit and offset count listings."""
    response.headers["Cache-Control"] = "private, no-store"
    return await list_buyer_proposals(session, user.id, limit, offset)


@router.get("/seller", response_model=ProposalGroupsResponse)
async def get_seller_proposals(
    user: CurrentUser,
    session: Session,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProposalGroupsResponse:
    """Proposals on the signed-in user's listings; limit and offset count listings."""
    response.headers["Cache-Control"] = "private, no-store"
    return await list_seller_proposals(session, user.id, limit, offset)


@router.get(
    "/{proposal_id}",
    response_model=ProposalDetail,
    responses={404: {"description": "Unknown, or the caller is not part of it"}},
)
async def get_proposal(
    proposal_id: UUID, user: CurrentUser, session: Session, response: Response
) -> ProposalDetail:
    """One proposal, for the buyer who made it or the seller who received it."""
    response.headers["Cache-Control"] = "private, no-store"
    proposal = await find_proposal(session, proposal_id, user.id)
    if proposal is None:
        raise HTTPException(404, "Proposal not found.")
    return proposal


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


@router.post("/{proposal_id}/accept", response_model=ProposalResponse)
async def post_accept_proposal(
    proposal_id: UUID,
    user: CurrentUser,
    session: Session,
    response: Response,
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> ProposalResponse:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await seller_proposal_action(
            session, proposal_id, user.id, "accept", idempotency_key
        )
    except (ProposalNotFound, ProposalConflict) as error:
        raise action_error(error) from None


@router.post("/{proposal_id}/reject", response_model=ProposalResponse)
async def post_reject_proposal(
    proposal_id: UUID, user: CurrentUser, session: Session, response: Response
) -> ProposalResponse:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await seller_proposal_action(session, proposal_id, user.id, "reject")
    except (ProposalNotFound, ProposalConflict) as error:
        raise action_error(error) from None
