"""Proposal reads and buyer actions.

Actions lock the listing before locking any proposal.
"""

from collections import defaultdict
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.listing import Listing
from app.models.listing_logistics import ListingLogistics
from app.models.proposal import Proposal
from app.models.proposal_acceptance import ProposalAcceptance
from app.models.proposal_creation import ProposalCreation
from app.models.user import User
from app.repositories.users import public_profile
from app.schemas.proposal import (
    CreateProposal,
    ProposalDetail,
    ProposalGroup,
    ProposalGroupsResponse,
    ProposalListing,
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


def proposal_with_buyer(proposal: Proposal, buyer: User) -> ProposalWithBuyer:
    return ProposalWithBuyer(
        **proposal_response(proposal).model_dump(), buyer=public_profile(buyer)
    )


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
    # The listing lock makes concurrent submissions check this one at a time.
    pending = await session.scalar(
        select(Proposal.id)
        .where(
            Proposal.listing_id == listing.id,
            Proposal.buyer_id == buyer_id,
            Proposal.status == "pending",
        )
        .limit(1)
    )
    if pending is not None:
        raise ProposalConflict(
            "You already have a pending proposal on this listing. "
            "Withdraw it before making a new one."
        )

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


async def find_proposal(
    session: AsyncSession, proposal_id: UUID, viewer_id: UUID
) -> ProposalDetail | None:
    """One proposal, for its buyer or its seller. Nobody else learns it exists."""
    row = (
        await session.execute(
            select(Proposal, User, Listing)
            .join(Listing, Listing.id == Proposal.listing_id)
            .join(User, User.id == Proposal.buyer_id)
            .where(
                Proposal.id == proposal_id,
                or_(Proposal.buyer_id == viewer_id, Listing.publisher_id == viewer_id),
            )
            .options(joinedload(Listing.publisher), selectinload(Listing.images))
        )
    ).one_or_none()
    if row is None:
        return None
    proposal, buyer, listing = row
    return ProposalDetail(
        **proposal_with_buyer(proposal, buyer).model_dump(),
        listing=proposal_listing(listing),
        seller=public_profile(listing.publisher),
        viewer="buyer" if proposal.buyer_id == viewer_id else "seller",
    )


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
        items=[proposal_with_buyer(proposal, buyer) for proposal, buyer in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


async def list_buyer_proposals(
    session: AsyncSession, buyer_id: UUID, limit: int, offset: int
) -> ProposalGroupsResponse:
    """Every proposal this user made, grouped by listing."""
    return await list_proposal_groups(
        session, Proposal.buyer_id == buyer_id, limit, offset
    )


async def list_seller_proposals(
    session: AsyncSession, seller_id: UUID, limit: int, offset: int
) -> ProposalGroupsResponse:
    """Every proposal on this user's listings, grouped by listing."""
    return await list_proposal_groups(
        session, Listing.publisher_id == seller_id, limit, offset
    )


async def list_proposal_groups(
    session: AsyncSession, visible: ColumnElement[bool], limit: int, offset: int
) -> ProposalGroupsResponse:
    """Group the visible proposals by listing, latest change first in both levels."""
    total = await session.scalar(
        select(func.count(Proposal.listing_id.distinct()))
        .join(Listing, Listing.id == Proposal.listing_id)
        .where(visible)
    )
    # Choose the page of listings first, then load only their proposals.
    listing_ids = (
        await session.scalars(
            select(Proposal.listing_id)
            .join(Listing, Listing.id == Proposal.listing_id)
            .where(visible)
            .group_by(Proposal.listing_id)
            .order_by(func.max(Proposal.updated_at).desc(), Proposal.listing_id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    listings = {
        listing.id: listing
        for listing in await session.scalars(
            select(Listing)
            .where(Listing.id.in_(listing_ids))
            .options(joinedload(Listing.publisher), selectinload(Listing.images))
        )
    }
    rows = await session.execute(
        select(Proposal, User)
        .join(Listing, Listing.id == Proposal.listing_id)
        .join(User, User.id == Proposal.buyer_id)
        .where(visible, Proposal.listing_id.in_(listing_ids))
        .order_by(Proposal.updated_at.desc(), Proposal.id.desc())
    )
    proposals = defaultdict(list)
    for proposal, buyer in rows:
        proposals[proposal.listing_id].append(proposal_with_buyer(proposal, buyer))
    return ProposalGroupsResponse(
        items=[
            ProposalGroup(
                listing=proposal_listing(listings[listing_id]),
                proposals=proposals[listing_id],
            )
            for listing_id in listing_ids
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def proposal_listing(listing: Listing) -> ProposalListing:
    return ProposalListing(
        id=listing.id,
        title=listing.title,
        cover_image=listing.cover_image or "",
        status=listing.status,
        publisher={"id": str(listing.publisher.id), "name": listing.publisher.username},
    )


async def seller_proposal_action(
    session: AsyncSession,
    proposal_id: UUID,
    seller_id: UUID,
    action: str,
    key: UUID | None = None,
) -> ProposalResponse:
    # Do not expose other sellers' proposal IDs, and do not lock the proposal first.
    listing_id = await session.scalar(
        select(Proposal.listing_id)
        .join(Listing, Listing.id == Proposal.listing_id)
        .where(Proposal.id == proposal_id, Listing.publisher_id == seller_id)
    )
    if listing_id is None:
        raise ProposalNotFound()
    if action == "accept":
        reserved = await session.scalar(
            insert(ProposalAcceptance)
            .values(seller_id=seller_id, idempotency_key=key, proposal_id=proposal_id)
            .on_conflict_do_nothing()
            .returning(ProposalAcceptance.idempotency_key)
        )
        if reserved is None:
            previous = await session.get(ProposalAcceptance, (seller_id, key))
            if previous.proposal_id != proposal_id:
                raise ProposalConflict(
                    "This acceptance key was used for another proposal."
                )
            return ProposalResponse.model_validate(previous.response)
    listing = await session.scalar(
        select(Listing)
        .where(Listing.id == listing_id, Listing.publisher_id == seller_id)
        .with_for_update()
    )
    if listing is None:
        raise ProposalNotFound()
    proposal = await session.scalar(
        select(Proposal).where(Proposal.id == proposal_id).with_for_update()
    )
    if action == "reject" and proposal.status == "rejected":
        response = proposal_response(proposal)
        await session.commit()
        return response
    if proposal.status != "pending":
        raise ProposalConflict(
            "Only a pending proposal can be "
            + ("accepted." if action == "accept" else "rejected.")
        )
    now = datetime.now(timezone.utc)
    if action == "accept":
        buyer = await session.get(User, proposal.buyer_id)
        if buyer is None or buyer.status == "banned":
            raise ProposalConflict("This buyer cannot complete a transaction.")
        if listing.status != "available" or listing.quantity < proposal.quantity:
            raise ProposalConflict("This listing no longer has enough available stock.")
        listing.quantity -= proposal.quantity
        listing.updated_at = now
        if listing.quantity == 0:
            listing.status = "sold"
        proposal.status = "accepted"
    else:
        proposal.status = "rejected"
    proposal.updated_at = now
    await session.flush()
    if action == "accept":
        # Creation/withdrawal also lock this listing first. No concurrent new
        # proposal can slip past the stock recheck (phantoms), or invert locks.
        await session.execute(
            update(Proposal)
            .where(
                Proposal.listing_id == listing_id,
                Proposal.status == "pending",
                Proposal.quantity > listing.quantity,
            )
            .values(status="outofstock", updated_at=now)
        )
    response = proposal_response(proposal)
    if action == "accept":
        await session.execute(
            update(ProposalAcceptance)
            .where(
                ProposalAcceptance.seller_id == seller_id,
                ProposalAcceptance.idempotency_key == key,
            )
            .values(response=response.model_dump(mode="json"))
        )
    await session.commit()
    return response
