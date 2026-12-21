"""A buyer's offer on a listing. It becomes a deal when the seller accepts it."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    Uuid,
    desc,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Proposal(Base):
    __tablename__ = "proposals"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_proposals_quantity_positive"),
        CheckConstraint(
            "total_price >= 0", name="ck_proposals_total_price_nonnegative"
        ),
        CheckConstraint(
            "logistic_method IN ('pickup', 'dropoff', 'delivery')",
            name="ck_proposals_logistic_method",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'withdrawn', 'outofstock')",
            name="ck_proposals_status",
        ),
        # A seller reads the proposals on one listing; accepting one proposal
        # also checks the other pending proposals on the same listing.
        Index("ix_proposals_listing_id_status", "listing_id", "status"),
        # A buyer reads their own proposals, most recently changed first.
        Index("ix_proposals_buyer_id_updated_at", "buyer_id", desc("updated_at")),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    # No cascade: an accepted proposal is the record of a deal, so the listing
    # and the buyer cannot be deleted from under it.
    listing_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("listings.id", name="fk_proposals_listing_id_listings")
    )
    buyer_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", name="fk_proposals_buyer_id_users")
    )
    # The offer cannot be edited. To change it the buyer withdraws this
    # proposal and creates a new one.
    quantity: Mapped[int] = mapped_column(Integer)
    total_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    logistic_method: Mapped[str] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    # Starts as pending. Every other status is final.
    status: Mapped[str] = mapped_column(Text, server_default="pending")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    # The only change after creation is the status, so this is the time the
    # proposal reached its final status.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
