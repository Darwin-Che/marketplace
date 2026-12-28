"""Seller-scoped durable acceptance receipts, committed with stock changes."""

from uuid import UUID

from sqlalchemy import ForeignKey, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ProposalAcceptance(Base):
    __tablename__ = "proposal_acceptances"
    seller_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    idempotency_key: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    proposal_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("proposals.id"))
    response: Mapped[dict | None] = mapped_column(JSONB)
