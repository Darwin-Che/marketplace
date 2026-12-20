"""A user's report of a listing, for the backoffice to review."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    Uuid,
    desc,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('fake_item', 'scam', 'prohibited_item', "
            "'misleading_info', 'other')",
            name="ck_reports_reason",
        ),
        CheckConstraint(
            "status IN ('open', 'resolved', 'dismissed')",
            name="ck_reports_status",
        ),
        # One report per user per listing.
        UniqueConstraint(
            "reporter_id", "listing_id", name="uq_reports_reporter_listing"
        ),
        # Backoffice reads open reports, newest first.
        Index("ix_reports_status_created_at", "status", desc("created_at")),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    reporter_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", name="fk_reports_reporter_id_users")
    )
    listing_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "listings.id",
            name="fk_reports_listing_id_listings",
            ondelete="CASCADE",
        ),
    )
    reason: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    # Backoffice moves a report from open to resolved or dismissed.
    status: Mapped[str] = mapped_column(Text, server_default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
