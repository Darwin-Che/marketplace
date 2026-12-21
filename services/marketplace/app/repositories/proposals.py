"""Buyer proposal actions. Lock the listing before locking any proposal."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listing import Listing
from app.models.listing_logistics import ListingLogistics
from app.models.proposal import Proposal
from app.models.proposal_creation import ProposalCreation
from app.models.user import User
from app.schemas.proposal import CreateProposal, ProposalResponse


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
