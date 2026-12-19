from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.image_processing import MAX_UPLOAD_BYTES


class CreateAsset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: UUID
    size: int = Field(gt=0, le=MAX_UPLOAD_BYTES, strict=True)


class UploadTicket(BaseModel):
    id: UUID
    upload_url: str | None
    headers: dict[str, str]
    expires_at: datetime
    status: Literal["pending", "ready"]


class ReadyAsset(BaseModel):
    id: UUID
    status: Literal["ready"] = "ready"
    url: str
