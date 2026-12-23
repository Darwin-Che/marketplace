"""Atomic creation of a conversation and its two participants."""

from uuid import UUID

from sqlalchemy import case, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import Conversation, ConversationParticipant, Message
from app.models.user import User
from app.repositories.users import public_profile
from app.schemas.conversation import ConversationSummary, MessageResponse


async def create_conversation(
    session: AsyncSession,
    buyer_id: UUID,
    seller_id: UUID,
    listing_context: dict | None = None,
) -> tuple[UUID, bool]:
    low, high = sorted((buyer_id, seller_id))
    conversation_id = await session.scalar(
        insert(Conversation)
        .values(user_low_id=low, user_high_id=high, listing_context=listing_context)
        .on_conflict_do_nothing(constraint="uq_conversations_pair")
        .returning(Conversation.id)
    )
    created = conversation_id is not None
    if created:
        await session.execute(
            insert(ConversationParticipant),
            [
                {"conversation_id": conversation_id, "user_id": user_id}
                for user_id in (low, high)
            ],
        )
    else:
        # The conflicting insert waits for the other transaction to commit.
        # A fresh SELECT then sees the conversation and both participants.
        conversation_id = (
            await session.execute(
                select(Conversation.id).where(
                    Conversation.user_low_id == low,
                    Conversation.user_high_id == high,
                )
            )
        ).scalar_one()
    if not created and listing_context is not None:
        await session.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(listing_context=listing_context)
        )
    await session.commit()
    return conversation_id, created


async def list_conversations(
    session: AsyncSession, user_id: UUID
) -> list[ConversationSummary]:
    latest_id = (
        select(Message.id)
        .where(Message.conversation_id == Conversation.id)
        .order_by(Message.seq.desc())
        .limit(1)
        .correlate(Conversation)
        .scalar_subquery()
    )
    unread = (
        select(Message.id)
        .where(
            Message.conversation_id == Conversation.id,
            Message.sender_id != user_id,
            Message.seq > ConversationParticipant.read_mark_seq,
        )
        .correlate(Conversation, ConversationParticipant)
        .exists()
    )
    rows = (
        await session.execute(
            select(
                Conversation,
                ConversationParticipant.read_mark_seq,
                User,
                Message,
                unread,
            )
            .join(
                ConversationParticipant,
                ConversationParticipant.conversation_id == Conversation.id,
            )
            .join(
                User,
                User.id
                == case(
                    (Conversation.user_low_id == user_id, Conversation.user_high_id),
                    else_=Conversation.user_low_id,
                ),
            )
            .outerjoin(Message, Message.id == latest_id)
            .where(ConversationParticipant.user_id == user_id)
            .order_by(Conversation.last_activity_at.desc(), Conversation.id.desc())
        )
    ).all()
    return [
        ConversationSummary(
            id=conversation.id,
            listing=conversation.listing_context,
            other_user=public_profile(other),
            created_at=conversation.created_at,
            last_activity_at=conversation.last_activity_at,
            latest_message=MessageResponse.model_validate(message) if message else None,
            read_mark_seq=mark,
            has_unread=has_unread,
        )
        for conversation, mark, other, message, has_unread in rows
    ]
