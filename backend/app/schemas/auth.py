
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

from app.schemas.common import (
    validate_non_empty_text,
    validate_phone_number,
)
from app.schemas.complaint import ComplaintResponse
from app.schemas.customer import CustomerResponse
from app.schemas.service_request import ServiceRequestResponse
from app.schemas.test_drive_request import TestDriveRequestResponse


# ============================================================
# CUSTOMER SESSION SCHEMAS
# ============================================================

class CustomerSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        ...,
        min_length=2,
        max_length=120,
        examples=["Aarav Sharma"],
    )

    phone: str = Field(
        ...,
        min_length=10,
        max_length=20,
        examples=["+919876543210"],
    )

    email: EmailStr | None = Field(
        default=None,
        examples=["aarav@example.com"],
    )

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        cleaned = validate_non_empty_text(value, "name")

        if len(cleaned) < 2:
            raise ValueError(
                "name must be at least 2 characters long"
            )

        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: EmailStr | None,
    ) -> str | None:
        if value is None:
            return None

        return str(value).strip().lower()

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return validate_phone_number(value)


class CustomerSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    customer: CustomerResponse


# ============================================================
# CUSTOMER OTP SCHEMAS
# ============================================================

class CustomerOTPRequest(CustomerSessionRequest):
    """
    Customer details submitted when requesting an OTP.
    """
    pass


class CustomerOTPRequestResponse(BaseModel):
    challenge_id: str
    message: str
    expires_in: int
    development_otp: str | None = None


class CustomerOTPVerifyRequest(CustomerSessionRequest):
    """
    Customer details and OTP submitted during verification.
    """

    challenge_id: str = Field(
        ...,
        min_length=20,
        max_length=64,
    )

    otp: str = Field(
        ...,
        min_length=6,
        max_length=6,
        pattern=r"^\d{6}$",
        examples=["123456"],
    )


# ============================================================
# CUSTOMER BOOKINGS SCHEMA
# ============================================================

class CustomerBookingsResponse(BaseModel):
    service_requests: list[ServiceRequestResponse]
    test_drive_requests: list[TestDriveRequestResponse]
    complaints: list[ComplaintResponse]


# ============================================================
# ADMIN AUTHENTICATION SCHEMAS
# ============================================================

class AdminLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        ...,
        min_length=2,
        max_length=80,
    )

    password: str = Field(
        ...,
        min_length=4,
        max_length=200,
    )

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        cleaned = validate_non_empty_text(
            value,
            "username",
        ).lower()

        if len(cleaned) < 2:
            raise ValueError(
                "username must be at least 2 characters long"
            )

        return cleaned


class AdminUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str | None


class AdminLoginResponse(BaseModel):
    admin: AdminUserResponse
    csrf_token: str
    expires_in: int


class AdminMeResponse(BaseModel):
    authenticated: bool = True
    auth_mode: str
    admin: AdminUserResponse | None = None
    csrf_token: str | None = None
