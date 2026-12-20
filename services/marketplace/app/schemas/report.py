from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator

ReportReason = Literal[
    "fake_item", "scam", "prohibited_item", "misleading_info", "other"
]


class ReportRequest(BaseModel):
    listing_id: str = Field(min_length=1)
    reason: ReportReason
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def blank_note_is_none(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()


class ReportResponse(BaseModel):
    id: str
    listing_id: str
    reason: ReportReason
    note: str | None
    status: Literal["open", "resolved", "dismissed"]
    created_at: AwareDatetime
