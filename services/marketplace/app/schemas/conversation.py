"""Conversations can only be started through a listing."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.user import PublicProfile


class ConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    listing_id: UUID


class ConversationResponse(BaseModel):
    id: UUID
    seller_id: UUID
    created: bool


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=4000)
    client_idem_id: UUID

    @field_validator("body")
    @classmethod
    def nonblank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank")
        return value


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    conversation_id: UUID
    client_idem_id: UUID
    sender_id: UUID
    seq: int
    body: str
    sent_at: datetime


class ConversationListing(BaseModel):
    id: UUID
    title: str
    cover_image: str
    price: float


class ConversationSummary(BaseModel):
    listing: ConversationListing | None = None
    id: UUID
    other_user: PublicProfile
    created_at: datetime
    last_activity_at: datetime
    latest_message: MessageResponse | None
    read_mark_seq: int
    has_unread: bool


class ReadMarkRequest(BaseModel):
    seq: int = Field(ge=0)
