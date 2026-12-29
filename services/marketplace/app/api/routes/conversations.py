"""Start or reuse a conversation with the seller of an available listing."""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, select, update

from app.api.auth import CurrentUser
from app.api.dependencies import Session
from app.models.chat import Conversation, ConversationParticipant, Message
from app.repositories.conversations import create_conversation, list_conversations
from app.repositories.listings import find_available_listing
from app.schemas.conversation import (
    ConversationRequest,
    ConversationResponse,
    ConversationSummary,
    MessageRequest,
    MessageResponse,
    ReadMarkRequest,
)
from app.socket_server import broadcast_message

router = APIRouter(prefix="/conversations", tags=["conversations"])
logger = logging.getLogger(__name__)


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=201,
    responses={
        200: {"model": ConversationResponse, "description": "Existing conversation"},
        400: {"description": "Cannot chat with yourself"},
        401: {"description": "Not signed in"},
        404: {"description": "Listing not found or unavailable"},
    },
)
async def start_conversation(
    body: ConversationRequest,
    user: CurrentUser,
    session: Session,
    response: Response,
) -> ConversationResponse:
    listing = await find_available_listing(session, body.listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    seller_id = UUID(listing.publisher.id)
    if seller_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot chat with yourself.")
    conversation_id, created = await create_conversation(
        session,
        user.id,
        seller_id,
        listing_context={
            "id": listing.id,
            "title": listing.title,
            "cover_image": listing.cover_image,
            "price": listing.price,
        },
    )
    response.status_code = 201 if created else 200
    response.headers["Cache-Control"] = "no-store"
    return ConversationResponse(
        id=conversation_id, seller_id=seller_id, created=created
    )


async def require_participant(session, conversation_id, user_id):
    participant = await session.get(ConversationParticipant, (conversation_id, user_id))
    if participant is None:
        raise HTTPException(status_code=404, detail="Conversation not found")


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
async def read_messages(
    conversation_id: UUID,
    user: CurrentUser,
    session: Session,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before_seq: Annotated[int | None, Query(ge=1)] = None,
    after_seq: Annotated[int | None, Query(ge=0)] = None,
) -> list[MessageResponse]:
    await require_participant(session, conversation_id, user.id)
    if before_seq is not None and after_seq is not None:
        raise HTTPException(
            status_code=422, detail="Use either before_seq or after_seq"
        )
    query = select(Message).where(Message.conversation_id == conversation_id)
    if after_seq is not None:
        query = query.where(Message.seq > after_seq).order_by(Message.seq)
    else:
        if before_seq is not None:
            query = query.where(Message.seq < before_seq)
        query = query.order_by(Message.seq.desc())
    messages = list((await session.scalars(query.limit(limit))).all())
    if after_seq is None:
        messages.reverse()
    response.headers["Cache-Control"] = "no-store"
    return [MessageResponse.model_validate(message) for message in messages]


@router.post("/{conversation_id}/send", response_model=MessageResponse, status_code=201)
async def send_message(
    conversation_id: UUID,
    body: MessageRequest,
    user: CurrentUser,
    session: Session,
    response: Response,
) -> MessageResponse:
    await require_participant(session, conversation_id, user.id)
    conversation = await session.scalar(
        select(Conversation).where(Conversation.id == conversation_id).with_for_update()
    )
    existing = await session.scalar(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.sender_id == user.id,
            Message.client_idem_id == body.client_idem_id,
        )
    )
    response.headers["Cache-Control"] = "no-store"
    if existing is not None:
        if existing.body != body.body:
            raise HTTPException(
                status_code=409, detail="Retry must use the same message."
            )
        response.status_code = 200
        result = MessageResponse.model_validate(existing)
        await session.commit()
        return result
    message = Message(
        conversation_id=conversation_id,
        sender_id=user.id,
        seq=conversation.next_seq,
        body=body.body,
        client_idem_id=body.client_idem_id,
    )
    conversation.next_seq += 1
    session.add(message)
    await session.flush()
    await session.refresh(message)
    conversation.last_activity_at = message.sent_at
    result = MessageResponse.model_validate(message)
    await session.commit()

    try:
        await broadcast_message(
            conversation.user_low_id,
            conversation.user_high_id,
            result,
            session=session,
        )
    except Exception:
        logger.exception(f"[SOCKET] Failed to broadcast msg {result.id}")
    return result


@router.get("", response_model=list[ConversationSummary])
async def conversation_list(user: CurrentUser, session: Session, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return await list_conversations(session, user.id)


@router.post("/{conversation_id}/read", status_code=204)
async def mark_read(
    conversation_id: UUID, body: ReadMarkRequest, user: CurrentUser, session: Session
):
    await require_participant(session, conversation_id, user.id)
    last_seq = await session.scalar(
        select(Conversation.next_seq).where(Conversation.id == conversation_id)
    )
    if body.seq >= last_seq:
        raise HTTPException(
            status_code=422, detail="Cannot mark unseen messages as read"
        )
    await session.execute(
        update(ConversationParticipant)
        .where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user.id,
        )
        .values(
            read_mark_seq=func.greatest(ConversationParticipant.read_mark_seq, body.seq)
        )
    )
    await session.commit()
