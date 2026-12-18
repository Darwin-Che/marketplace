"""Editable plaintext passcodes for seeded development accounts only."""

from uuid import UUID

from sqlalchemy import ForeignKey, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SeedCredential(Base):
    __tablename__ = "seed_credentials"

    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    passcode: Mapped[str] = mapped_column(Text)
