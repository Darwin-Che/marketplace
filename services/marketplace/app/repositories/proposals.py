"""Proposal reads and buyer actions.

Actions lock the listing before locking any proposal.
"""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listing import Listing
from app.models.listing_logistics import ListingLogistics
from app.models.proposal import Proposal
from app.models.proposal_creation import ProposalCreation
from app.models.user import User
from app.repositories.users import public_profile
from app.schemas.proposal import (
    CreateProposal,
    ProposalResponse,
    ProposalsResponse,
    ProposalWithBuyer,
)


class ProposalNotFound(Exception):
    """The listing or the buyer's proposal is not accessible."""


class OwnListing(Exception):
    """A seller cannot propose buying their own listing."""


class ProposalConflict(Exception):
    """The request conflicts with stock, a previous key, or a terminal status."""


class UnsupportedLogistics(Exception):
    """The seller does not offer the selected logistics method."""


def proposal_response(proposal: Proposal) -> ProposalResponse:
    return ProposalResponse.model_validate(proposal, from_attributes=True)


async def create_proposal(
    session: AsyncSession, data: CreateProposal, buyer_id: UUID, key: UUID
) -> ProposalResponse:
    payload = data.model_dump(mode="json")
    payload["total_price"] = format(data.total_price, ".2f")
    identity = {"buyer_id": buyer_id, "idempotency_key": key}
    # Reserve before taking the listing lock. Concurrent retries serialize on
    # this primary key; a rollback releases the key without leaving an offer.
    reserved = await session.scalar(
        insert(ProposalCreation)
        .values(**identity, request=payload)
        .on_conflict_do_nothing()
        .returning(ProposalCreation.idempotency_key)
    )
    if reserved is None:
        previous = await session.get(ProposalCreation, (buyer_id, key))
        if previous.request != payload:
            raise ProposalConflict(
                "This submission key was used with different details."
            )
        return ProposalResponse.model_validate(previous.response)

    listing = await session.scalar(
        select(Listing).where(Listing.id == data.listing_id).with_for_update()
    )
    if listing is None or listing.status != "available":
        raise ProposalNotFound()
    seller = await session.get(User, listing.publisher_id)
    if seller is None or seller.status == "banned":
        raise ProposalNotFound()
    if listing.publisher_id == buyer_id:
        raise OwnListing()
    if data.quantity > listing.quantity:
        raise ProposalConflict("The requested quantity is no longer available.")
    method = await session.scalar(
        select(ListingLogistics.id).where(
            ListingLogistics.listing_id == listing.id,
            ListingLogistics.method == data.logistic_method,
        )
    )
    if method is None:
        raise UnsupportedLogistics()

    proposal = Proposal(**data.model_dump(), buyer_id=buyer_id)
    session.add(proposal)
    await session.flush()
    response = proposal_response(proposal)
    await session.execute(
        update(ProposalCreation)
        .where(
            ProposalCreation.buyer_id == buyer_id,
            ProposalCreation.idempotency_key == key,
        )
        .values(response=response.model_dump(mode="json"))
    )
    # An offer does not reserve or deduct stock. The seller's accept action
    # will use the same listing-first lock order to decide the actual sale.
    await session.commit()
    return response


async def withdraw_proposal(
    session: AsyncSession, proposal_id: UUID, buyer_id: UUID
) -> ProposalResponse:
    # Read only the parent ID first; acquiring the proposal lock here would
    # invert the listing-first order used by creation and seller actions.
    listing_id = await session.scalar(
        select(Proposal.listing_id).where(
            Proposal.id == proposal_id, Proposal.buyer_id == buyer_id
        )
    )
    if listing_id is None:
        raise ProposalNotFound()
    listing = await session.scalar(
        select(Listing).where(Listing.id == listing_id).with_for_update()
    )
    if listing is None:
        raise ProposalNotFound()
    proposal = await session.scalar(
        select(Proposal)
        .where(Proposal.id == proposal_id, Proposal.buyer_id == buyer_id)
        .with_for_update()
    )
    if proposal is None:
        raise ProposalNotFound()
    if proposal.status == "withdrawn":
        # A lost response can be retried without changing the terminal time.
        response = proposal_response(proposal)
        await session.commit()
        return response
    if proposal.status != "pending":
        raise ProposalConflict("Only a pending proposal can be withdrawn.")
    proposal.status = "withdrawn"
    proposal.updated_at = datetime.now(timezone.utc)
    await session.flush()
    response = proposal_response(proposal)
    await session.commit()
    return response


async def list_listing_proposals(
    session: AsyncSession, listing_id: UUID, viewer_id: UUID, limit: int, offset: int
) -> ProposalsResponse:
    """The viewer's proposals on one listing, or all of them for its seller.

    The listing may have any status, so both sides keep their history after it
    sells. An unknown listing and one without visible proposals both give an
    empty list, which does not reveal whether a private listing exists.
    """
    visible = (
        Proposal.listing_id == listing_id,
        or_(Proposal.buyer_id == viewer_id, Listing.publisher_id == viewer_id),
    )
    total = await session.scalar(
        select(func.count())
        .select_from(Proposal)
        .join(Listing, Listing.id == Proposal.listing_id)
        .where(*visible)
    )
    rows = await session.execute(
        select(Proposal, User)
        .join(Listing, Listing.id == Proposal.listing_id)
        .join(User, User.id == Proposal.buyer_id)
        .where(*visible)
        .order_by(Proposal.updated_at.desc(), Proposal.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return ProposalsResponse(
        items=[
            ProposalWithBuyer(
                **proposal_response(proposal).model_dump(), buyer=public_profile(buyer)
            )
            for proposal, buyer in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
