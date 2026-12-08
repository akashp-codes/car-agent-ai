from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import validate_non_empty_text, validate_phone_number

ComplaintStatus = Literal["open", "in_progress", "resolved", "closed"]


class ComplaintCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = Field(default=None, gt=0)
    customer_name: str = Field(..., min_length=2, max_length=120, examples=["Meera Iyer"])
    phone: str = Field(..., min_length=10, max_length=20, examples=["+919900112233"])
    subject: str = Field(..., min_length=3, max_length=200, examples=["Delayed service delivery"])
    description: str = Field(
        ...,
        min_length=5,
        max_length=5000,
        examples=["Vehicle was scheduled for 5 PM pickup but update is pending."],
    )

    @field_validator("customer_name")
    @classmethod
    def check_customer_name(cls, value: str) -> str:
        cleaned = validate_non_empty_text(value, "customer_name")
        if len(cleaned) < 2:
            raise ValueError("customer_name must be at least 2 characters long")
        return cleaned

    @field_validator("subject")
    @classmethod
    def check_subject(cls, value: str) -> str:
        cleaned = validate_non_empty_text(value, "subject")
        if len(cleaned) < 3:
            raise ValueError("subject must be at least 3 characters long")
        return cleaned

    @field_validator("description")
    @classmethod
    def check_description(cls, value: str) -> str:
        cleaned = validate_non_empty_text(value, "description")
        if len(cleaned) < 5:
            raise ValueError("description must be at least 5 characters long")
        return cleaned

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return validate_phone_number(value)


class ComplaintStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ComplaintStatus


class ComplaintResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int | None
    customer_name: str
    phone: str
    subject: str
    description: str
    status: ComplaintStatus
    created_at: datetime
    updated_at: datetime
