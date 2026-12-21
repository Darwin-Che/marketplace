"""Buyer input and shared proposal action responses."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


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
