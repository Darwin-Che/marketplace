"""Ordered image URLs belonging to a listing."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.listing import Listing


class ListingImage(Base):
    __tablename__ = "listing_images"
    __table_args__ = (
        UniqueConstraint(
            "listing_id", "position", name="uq_listing_images_listing_position"
        ),
        CheckConstraint("position >= 0", name="ck_listing_images_position_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    listing_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "listings.id",
            name="fk_listing_images_listing_id_listings",
            ondelete="CASCADE",
        ),
    )
    listing: Mapped["Listing"] = relationship(back_populates="images")
    url: Mapped[str] = mapped_column(Text)
    asset_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("assets.id", name="fk_listing_images_asset_id"),
        unique=True,
    )
    position: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
