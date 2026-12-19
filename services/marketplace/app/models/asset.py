"""Owned uploads, kept private until their sanitized version is ready."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("owner_id", "upload_id", name="uq_assets_owner_upload"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'attached', 'failed', 'deleting')",
            name="ck_assets_status",
        ),
        Index("ix_assets_status_expires_at", "status", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE")
    )
    upload_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(Text)
    expected_size: Mapped[int] = mapped_column(Integer)
    raw_key: Mapped[str] = mapped_column(Text, unique=True)
    processed_key: Mapped[str | None] = mapped_column(Text)
    raw_generation: Mapped[str | None] = mapped_column(Text)
    processed_generation: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    processing_token: Mapped[UUID | None] = mapped_column(Uuid)
    processing_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    listing_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("listings.id", ondelete="SET NULL")
    )

    @property
    def url(self) -> str:
        return f"/api/assets/{self.id}/image"
