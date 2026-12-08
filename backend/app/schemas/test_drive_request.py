
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import (
    validate_future_or_today_date,
    validate_non_empty_text,
    validate_phone_number,
)

TestDriveStatus = Literal["pending", "confirmed", "completed", "cancelled"]


class TestDriveRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = Field(default=None, gt=0)
    customer_name: str = Field(
        ...,
        min_length=2,
        max_length=120,
        examples=["Rohan Kulkarni"],
    )
    phone: str = Field(
        ...,
        min_length=10,
        max_length=20,
        examples=["9876543210"],
    )
    vehicle_model: str = Field(
        ...,
        min_length=2,
        max_length=100,
        examples=["Tata Curvv.ev"],
    )
    preferred_date: date
    preferred_location: str = Field(
        ...,
        min_length=2,
        max_length=200,
        examples=["Pune Baner Showroom"],
    )

    @field_validator("customer_name", "vehicle_model", "preferred_location")
    @classmethod
    def check_text_fields(cls, value: str, info) -> str:
        cleaned = validate_non_empty_text(value, info.field_name)
        if len(cleaned) < 2:
            raise ValueError(
                f"{info.field_name} must be at least 2 characters long"
            )
        return cleaned

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return validate_phone_number(value)

    @field_validator("preferred_date")
    @classmethod
    def check_preferred_date(cls, value: date) -> date:
        return validate_future_or_today_date(value)


class TestDriveStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TestDriveStatus


class TestDriveRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int | None
    customer_name: str
    phone: str
    vehicle_model: str
    preferred_date: date
    preferred_location: str
    status: TestDriveStatus
    created_at: datetime
