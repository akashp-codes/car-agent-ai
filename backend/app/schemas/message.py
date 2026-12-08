from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import validate_non_empty_text


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: int = Field(..., gt=0)
    sender: Literal["customer", "assistant"]
    message: str = Field(..., min_length=1, max_length=5000, examples=["What is the real-world range of Nexon.ev?"])
    agent_name: str | None = Field(default=None, max_length=100, examples=["SalesAssistant"])

    @field_validator("message")
    @classmethod
    def check_message(cls, value: str) -> str:
        return validate_non_empty_text(value, "message")

    @field_validator("agent_name")
    @classmethod
    def check_agent_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_non_empty_text(value, "agent_name")


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    sender: Literal["customer", "assistant"]
    message: str
    agent_name: str | None
    created_at: datetime
