"""Region storage model shared by listings in the same location."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Region(Base):
    __tablename__ = "regions"
    __table_args__ = (
        UniqueConstraint(
            "state_code",
            "city",
            "postal_code",
            name="uq_regions_location",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    city: Mapped[str] = mapped_column(Text)
    state_code: Mapped[str] = mapped_column(Text)
    postal_code: Mapped[str | None] = mapped_column(Text)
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
    def label(self) -> str:
        return ", ".join(
            part for part in (self.city, self.state_code, self.postal_code) if part
        )
