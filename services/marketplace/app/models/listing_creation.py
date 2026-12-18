"""Durable, per-publisher results for retrying listing creation."""

from uuid import UUID

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ListingCreation(Base):
    __tablename__ = "listing_creations"

    publisher_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    idempotency_key: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    # A reservation is uncommitted until the listing and response are saved together.
    response: Mapped[dict | None] = mapped_column(JSONB)
