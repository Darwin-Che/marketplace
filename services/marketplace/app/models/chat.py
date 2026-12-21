"""One conversation per ordered pair of users."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("user_low_id", "user_high_id", name="uq_conversations_pair"),
        CheckConstraint("user_low_id < user_high_id", name="ck_conversations_order"),
        CheckConstraint("next_seq >= 1", name="ck_conversations_next_seq"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid4, server_default=func.gen_random_uuid()
    )
    user_low_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    user_high_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    listing_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    next_seq: Mapped[int] = mapped_column(BigInteger, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ConversationParticipant(Base):
    __tablename__ = "conversation_participants"
    __table_args__ = (
        CheckConstraint("read_mark_seq >= 0", name="ck_participants_read_mark"),
        Index("ix_participants_user", "user_id"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    read_mark_seq: Mapped[int] = mapped_column(BigInteger, server_default="0")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "sender_id"],
            [
                "conversation_participants.conversation_id",
                "conversation_participants.user_id",
            ],
            name="fk_messages_participant",
            ondelete="CASCADE",
        ),
        UniqueConstraint("conversation_id", "seq", name="uq_messages_seq"),
        UniqueConstraint(
            "conversation_id",
            "sender_id",
            "client_idem_id",
            name="uq_messages_idempotency",
        ),
        CheckConstraint("seq >= 1", name="ck_messages_seq"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid4, server_default=func.gen_random_uuid()
    )
    conversation_id: Mapped[UUID] = mapped_column(Uuid)
    sender_id: Mapped[UUID] = mapped_column(Uuid)
    seq: Mapped[int] = mapped_column(BigInteger)
    body: Mapped[str] = mapped_column(Text)
    client_idem_id: Mapped[UUID] = mapped_column(Uuid)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
