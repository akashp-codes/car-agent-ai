from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import validate_non_empty_text


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = Field(default=None, gt=0)
    session_id: str = Field(..., min_length=3, max_length=100, examples=["sess_nexon_ev_001"])
    title: str | None = Field(default=None, max_length=200, examples=["Nexon.ev Variant Inquiry"])

    @field_validator("session_id")
    @classmethod
    def check_session_id(cls, value: str) -> str:
        cleaned = validate_non_empty_text(value, "session_id")
        if len(cleaned) < 3:
            raise ValueError("session_id must be at least 3 characters long")
        return cleaned

    @field_validator("title")
    @classmethod
    def check_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_non_empty_text(value, "title")


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int | None
    session_id: str
    title: str | None
    created_at: datetime
    updated_at: datetime
