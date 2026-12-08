from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import (
    validate_future_or_today_date,
    validate_non_empty_text,
    validate_phone_number,
)

ServiceRequestStatus = Literal[
    "pending",
    "confirmed",
    "in_progress",
    "completed",
    "cancelled",
]


class ServiceRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = Field(default=None, gt=0)
    customer_name: str = Field(..., min_length=2, max_length=120, examples=["Priya Nair"])
    phone: str = Field(..., min_length=10, max_length=20, examples=["+919820098200"])
    vehicle_model: str = Field(..., min_length=2, max_length=100, examples=["Tata Harrier"])
    registration_number: str = Field(..., min_length=4, max_length=30, examples=["MH12AB1234"])
    service_type: str = Field(..., min_length=2, max_length=100, examples=["Periodic Maintenance"])
    preferred_date: date

    @field_validator("customer_name", "vehicle_model", "service_type")
    @classmethod
    def check_text_fields(cls, value: str, info) -> str:
        cleaned = validate_non_empty_text(value, info.field_name)
        if len(cleaned) < 2:
            raise ValueError(f"{info.field_name} must be at least 2 characters long")
        return cleaned

    @field_validator("registration_number")
    @classmethod
    def check_registration(cls, value: str) -> str:
        cleaned = validate_non_empty_text(value, "registration_number").upper()
        if len(cleaned) < 4:
            raise ValueError("registration_number must be at least 4 characters long")
        return cleaned

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return validate_phone_number(value)

    @field_validator("preferred_date")
    @classmethod
    def check_preferred_date(cls, value: date) -> date:
        return validate_future_or_today_date(value)


class ServiceRequestStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ServiceRequestStatus


class ServiceRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int | None
    customer_name: str
    phone: str
    vehicle_model: str
    registration_number: str
    service_type: str
    preferred_date: date
    status: ServiceRequestStatus
    created_at: datetime
