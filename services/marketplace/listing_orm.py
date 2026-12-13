"""Core listing storage model, separate from the Pydantic API schemas."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    desc,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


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

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(String(30))
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    quantity: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    status: Mapped[str] = mapped_column(Text, server_default="available")

    # Foreign keys and relationships follow when their target tables are defined.
    publisher_id: Mapped[str] = mapped_column(Text)
    region_id: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
