"""Logistics methods offered by a listing."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.listing import Listing


class ListingLogistics(Base):
    __tablename__ = "listing_logistics"
    __table_args__ = (
        UniqueConstraint(
            "listing_id", "method", name="uq_listing_logistics_listing_method"
        ),
        CheckConstraint(
            "method IN ('pickup', 'dropoff', 'delivery')",
            name="ck_listing_logistics_method",
        ),
        CheckConstraint(
            "(method = 'pickup' AND max_distance_km IS NULL) OR "
            "(method IN ('dropoff', 'delivery') AND max_distance_km IS NOT NULL "
            "AND max_distance_km > 0 "
            "AND max_distance_km < 'Infinity'::double precision)",
            name="ck_listing_logistics_distance",
        ),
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
            name="fk_listing_logistics_listing_id_listings",
            ondelete="CASCADE",
        ),
    )
    listing: Mapped["Listing"] = relationship(back_populates="logistics")
    method: Mapped[str] = mapped_column(Text)
    max_distance_km: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
