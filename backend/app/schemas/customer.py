from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.common import validate_non_empty_text, validate_phone_number


class CustomerBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=120, examples=["Aarav Sharma"])
    email: EmailStr | None = Field(default=None, examples=["aarav.sharma@example.com"])
    phone: str = Field(..., min_length=10, max_length=20, examples=["+919876543210"])

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        cleaned = validate_non_empty_text(value, "name")
        if len(cleaned) < 2:
            raise ValueError("name must be at least 2 characters long")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None
        return str(value).strip().lower()

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return validate_phone_number(value)


class CustomerCreate(CustomerBase):
    model_config = ConfigDict(extra="forbid")


class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=10, max_length=20)

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = validate_non_empty_text(value, "name")
        if len(cleaned) < 2:
            raise ValueError("name must be at least 2 characters long")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None
        return str(value).strip().lower()

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_phone_number(value)


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr | None
    phone: str
    created_at: datetime
    updated_at: datetime
