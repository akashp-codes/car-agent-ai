
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limiter import rate_limit_write
from app.core.security import (
    AuthActor,
    hash_token,
    require_admin_access,
    require_customer_session,
)
from app.database.session import get_db
from app.models.complaint import Complaint
from app.models.customer import Customer
from app.models.service_request import ServiceRequest
from app.models.test_drive_request import TestDriveRequest
from app.schemas.auth import (
    AdminLoginRequest,
    AdminLoginResponse,
    AdminMeResponse,
    AdminUserResponse,
    CustomerBookingsResponse,
    CustomerOTPRequest,
    CustomerOTPRequestResponse,
    CustomerOTPVerifyRequest,
    CustomerSessionRequest,
    CustomerSessionResponse,
)
from app.schemas.customer import CustomerResponse
from app.services import auth_service, otp_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _cookie_is_secure(request: Request) -> bool:
    if settings.cookie_secure is not None:
        return settings.cookie_secure
    return settings.is_production or request.url.scheme == "https"


# ============================================================
# CUSTOMER OTP AUTHENTICATION
# ============================================================

@router.post(
    "/customer/request-otp",
    response_model=CustomerOTPRequestResponse,
    summary="Request a customer login OTP",
    dependencies=[Depends(rate_limit_write)],
)
def request_customer_otp(
    payload: CustomerOTPRequest,
    db: Session = Depends(get_db),
) -> CustomerOTPRequestResponse:
    result = otp_service.request_customer_otp(db, payload)

    return CustomerOTPRequestResponse(**result)


@router.post(
    "/customer/verify-otp",
    response_model=CustomerSessionResponse,
    summary="Verify customer OTP and establish authenticated session",
    dependencies=[Depends(rate_limit_write)],
)
def verify_customer_otp(
    payload: CustomerOTPVerifyRequest,
    db: Session = Depends(get_db),
) -> CustomerSessionResponse:
    customer, access_token, expires_in = otp_service.verify_customer_otp(
        db,
        payload,
    )

    return CustomerSessionResponse(
        access_token=access_token,
        expires_in=expires_in,
        customer=CustomerResponse.model_validate(customer),
    )


@router.post(
    "/customer/session",
    status_code=status.HTTP_410_GONE,
    summary="Direct customer session creation is disabled; use OTP authentication",
    dependencies=[Depends(rate_limit_write)],
)
def create_customer_session_disabled(
    payload: CustomerSessionRequest,
):
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Direct customer login is disabled. Use the OTP authentication endpoints.",
    )


# ============================================================
# CUSTOMER PROFILE
# ============================================================

@router.get(
    "/customer/me",
    response_model=CustomerResponse,
    summary="Get the currently authenticated customer profile",
)
def get_customer_me(
    current_customer: Customer = Depends(require_customer_session),
) -> CustomerResponse:
    return CustomerResponse.model_validate(current_customer)


# ============================================================
# CUSTOMER BOOKINGS
# ============================================================

@router.get(
    "/customer/bookings",
    response_model=CustomerBookingsResponse,
    summary="List service requests, test drives, and complaints owned by the current customer",
)
def get_customer_bookings(
    current_customer: Customer = Depends(require_customer_session),
    db: Session = Depends(get_db),
) -> CustomerBookingsResponse:
    service_requests = list(
        db.scalars(
            select(ServiceRequest)
            .where(ServiceRequest.customer_id == current_customer.id)
            .order_by(ServiceRequest.id.desc())
        ).all()
    )

    test_drive_requests = list(
        db.scalars(
            select(TestDriveRequest)
            .where(TestDriveRequest.customer_id == current_customer.id)
            .order_by(TestDriveRequest.id.desc())
        ).all()
    )

    complaints = list(
        db.scalars(
            select(Complaint)
            .where(Complaint.customer_id == current_customer.id)
            .order_by(Complaint.id.desc())
        ).all()
    )

    return CustomerBookingsResponse(
        service_requests=service_requests,
        test_drive_requests=test_drive_requests,
        complaints=complaints,
    )


# ============================================================
# ADMIN LOGIN
# ============================================================

@router.post(
    "/admin/login",
    response_model=AdminLoginResponse,
    summary="Authenticate staff administrator and issue HttpOnly session cookie",
    dependencies=[Depends(rate_limit_write)],
)
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AdminLoginResponse:
    admin_user, raw_session_token, csrf_token, ttl = auth_service.authenticate_admin(
        db,
        username=payload.username,
        password=payload.password,
    )

    secure_cookie = _cookie_is_secure(request)

    response.set_cookie(
        key=settings.admin_cookie_name,
        value=raw_session_token,
        max_age=ttl,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        path="/",
    )

    response.set_cookie(
        key=settings.admin_csrf_cookie_name,
        value=csrf_token,
        max_age=ttl,
        httponly=False,
        secure=secure_cookie,
        samesite="lax",
        path="/",
    )

    return AdminLoginResponse(
        admin=AdminUserResponse.model_validate(admin_user),
        csrf_token=csrf_token,
        expires_in=ttl,
    )


# ============================================================
# ADMIN SESSION
# ============================================================

@router.get(
    "/admin/me",
    response_model=AdminMeResponse,
    summary="Verify active administrator session",
)
def admin_me(
    request: Request,
    response: Response,
    actor: AuthActor = Depends(require_admin_access),
    db: Session = Depends(get_db),
) -> AdminMeResponse:
    if actor.via_api_key:
        return AdminMeResponse(auth_mode="api_key")

    csrf_token = request.cookies.get(settings.admin_csrf_cookie_name)

    if actor.admin_session is not None and (
        not csrf_token
        or hash_token(csrf_token) != actor.admin_session.csrf_token_hash
    ):
        csrf_token = secrets.token_urlsafe(32)
        actor.admin_session.csrf_token_hash = hash_token(csrf_token)
        db.commit()

        response.set_cookie(
            key=settings.admin_csrf_cookie_name,
            value=csrf_token,
            max_age=max(60, int(settings.admin_session_ttl_seconds)),
            httponly=False,
            secure=_cookie_is_secure(request),
            samesite="lax",
            path="/",
        )

    return AdminMeResponse(
        auth_mode="cookie",
        admin=AdminUserResponse.model_validate(actor.admin_user),
        csrf_token=csrf_token,
    )


# ============================================================
# ADMIN LOGOUT
# ============================================================

@router.post(
    "/admin/logout",
    status_code=status.HTTP_200_OK,
    summary="Revoke active administrator session and clear cookies",
)
def admin_logout(
    request: Request,
    response: Response,
    actor: AuthActor = Depends(require_admin_access),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if actor.admin_session is not None:
        auth_service.revoke_admin_session(db, actor.admin_session)

    secure_cookie = _cookie_is_secure(request)

    response.delete_cookie(
        key=settings.admin_cookie_name,
        path="/",
        secure=secure_cookie,
        samesite="lax",
    )

    response.delete_cookie(
        key=settings.admin_csrf_cookie_name,
        path="/",
        secure=secure_cookie,
        samesite="lax",
    )

    return {"detail": "Logged out successfully."}
