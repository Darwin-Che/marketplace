"""Buyer input, shared proposal action responses, and proposal reads."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.schemas.listing import Publisher
from app.schemas.user import PublicProfile


class CreateProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    listing_id: UUID
    quantity: int = Field(ge=1, le=2147483647, strict=True)
    total_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    logistic_method: Literal["pickup", "dropoff", "delivery"]
    comment: str | None = Field(default=None, max_length=1000)


class ProposalResponse(CreateProposal):
    id: UUID
    buyer_id: UUID
    status: Literal["pending", "accepted", "rejected", "withdrawn", "outofstock"]
    created_at: AwareDatetime
    updated_at: AwareDatetime


class ProposalWithBuyer(ProposalResponse):
    # The seller needs to know who made each offer.
    buyer: PublicProfile


class ProposalsResponse(BaseModel):
    items: list[ProposalWithBuyer]
    total: int
    limit: int
    offset: int


class ProposalListing(BaseModel):
    """What a proposal shows about its listing.

    A buyer keeps seeing this after the listing is hidden, sold, or archived, so
    it leaves out the details that only the seller may still read.
    """

    id: UUID
    title: str
    cover_image: str
    status: Literal["available", "hidden", "sold", "archived"]
    publisher: Publisher


class ProposalDetail(ProposalWithBuyer):
    listing: ProposalListing
    seller: PublicProfile
    # Which side the signed-in user is on, so clients know what to offer them.
    viewer: Literal["buyer", "seller"]


class ProposalGroup(BaseModel):
    listing: ProposalListing
    proposals: list[ProposalWithBuyer]


class ProposalGroupsResponse(BaseModel):
    items: list[ProposalGroup]
    # Pagination counts listings, not proposals, so a group is never split.
    total: int
    limit: int
    offset: int
