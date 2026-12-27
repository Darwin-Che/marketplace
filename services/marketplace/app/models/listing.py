"""Core listing storage model, separate from the Pydantic API schemas."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    desc,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from app.models.user import User


class Listing(Base):
    __tablename__ = "listings"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_listings_price_nonnegative"),
        CheckConstraint("quantity >= 1", name="ck_listings_quantity_positive"),
        CheckConstraint(
            "status IN ('available', 'hidden', 'sold', 'archived')",
            name="ck_listings_status",
        ),
        Index(
            "ix_listings_status_created_at_id",
            "status",
            desc("created_at"),
            desc("id"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    title: Mapped[str] = mapped_column(String(30))
    description: Mapped[str | None] = mapped_column(Text)
    search_revision: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    quantity: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    status: Mapped[str] = mapped_column(Text, server_default="available")

    publisher_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", name="fk_listings_publisher_id_users")
    )
    publisher: Mapped[User] = relationship()
    region_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("regions.id", name="fk_listings_region_id_regions")
    )
    region: Mapped[Region] = relationship()
    images: Mapped[list[ListingImage]] = relationship(
        back_populates="listing",
        order_by=ListingImage.position,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    logistics: Mapped[list[ListingLogistics]] = relationship(
        back_populates="listing",
        order_by=ListingLogistics.method,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    @property
    def cover_image(self) -> str | None:
        if not self.images:
            return None
        return min(self.images, key=lambda image: image.position).url
