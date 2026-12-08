
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limiter import rate_limiter
from app.models.otp_challenge import OTPChallenge
from app.schemas.auth import (
    CustomerOTPVerifyRequest,
    CustomerSessionRequest,
)
from app.services import auth_service


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _otp_secret() -> bytes:
    secret = (settings.auth_secret_key or "").strip()

    if len(secret) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OTP authentication is not configured securely.",
        )

    return secret.encode("utf-8")


def _hash_otp(challenge_id: str, phone: str, otp: str) -> str:
    message = f"{challenge_id}:{phone}:{otp}".encode("utf-8")

    return hmac.new(
        _otp_secret(),
        message,
        hashlib.sha256,
    ).hexdigest()


def _check_phone_rate_limit(
    bucket: str,
    phone: str,
    limit: int,
) -> None:
    if not settings.rate_limit_enabled:
        return

    allowed, retry_after, _ = rate_limiter.check(
        bucket=bucket,
        client_ip=phone,
        max_requests=limit,
        window_seconds=settings.otp_request_rate_limit_window_seconds,
    )

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many OTP attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def _generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _deliver_otp(phone: str, otp: str) -> str | None:
    if settings.is_production and settings.otp_mock_sms_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mock OTP delivery is forbidden in production.",
        )

    if settings.otp_mock_sms_enabled and not settings.is_production:
        return otp

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="SMS delivery provider is not configured.",
    )


def request_customer_otp(
    db: Session,
    payload: CustomerSessionRequest,
) -> dict:
    _check_phone_rate_limit(
        "otp_phone_request",
        payload.phone,
        settings.otp_request_rate_limit_max_requests,
    )

    now = _now()

    latest = db.scalar(
        select(OTPChallenge)
        .where(OTPChallenge.phone == payload.phone)
        .order_by(OTPChallenge.id.desc())
        .limit(1)
    )

    if latest is not None:
        if latest.consumed_at is None and latest.revoked_at is None:
            elapsed = (
                now - _as_utc(latest.last_sent_at)
            ).total_seconds()

            if elapsed < settings.otp_resend_cooldown_seconds:
                retry_after = max(
                    1,
                    int(settings.otp_resend_cooldown_seconds - elapsed),
                )

                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Please wait before requesting another OTP.",
                    headers={"Retry-After": str(retry_after)},
                )

            latest.revoked_at = now

    otp = _generate_otp()
    challenge_id = secrets.token_urlsafe(32)

    expires_at = now + timedelta(
        seconds=settings.otp_expiry_seconds
    )

    development_otp = _deliver_otp(payload.phone, otp)

    challenge = OTPChallenge(
        challenge_id=challenge_id,
        phone=payload.phone,
        otp_hash=_hash_otp(challenge_id, payload.phone, otp),
        attempts=0,
        last_sent_at=now,
        expires_at=expires_at,
    )

    db.add(challenge)
    db.commit()

    return {
        "challenge_id": challenge_id,
        "message": "If the request can be processed, an OTP will be sent.",
        "expires_in": settings.otp_expiry_seconds,
        "development_otp": development_otp,
    }


def verify_customer_otp(
    db: Session,
    payload: CustomerOTPVerifyRequest,
):
    _check_phone_rate_limit(
        "otp_phone_verify",
        payload.phone,
        settings.otp_max_attempts,
    )

    challenge = db.scalar(
        select(OTPChallenge)
        .where(
            OTPChallenge.challenge_id == payload.challenge_id,
            OTPChallenge.phone == payload.phone,
        )
        .with_for_update()
    )

    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP challenge.",
        )

    now = _now()

    if (
        challenge.consumed_at is not None
        or challenge.revoked_at is not None
        or _as_utc(challenge.expires_at) <= now
        or challenge.attempts >= settings.otp_max_attempts
    ):
        if (
            challenge.consumed_at is None
            and challenge.revoked_at is None
        ):
            challenge.revoked_at = now
            db.commit()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP challenge.",
        )

    expected_hash = _hash_otp(
        challenge.challenge_id,
        challenge.phone,
        payload.otp,
    )

    if not hmac.compare_digest(
        expected_hash,
        challenge.otp_hash,
    ):
        challenge.attempts += 1

        if challenge.attempts >= settings.otp_max_attempts:
            challenge.revoked_at = now

        db.commit()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect OTP.",
        )

    challenge.consumed_at = now
    db.commit()

    customer_payload = CustomerSessionRequest(
        name=payload.name,
        phone=payload.phone,
        email=payload.email,
    )

    return auth_service.establish_customer_session(
        db,
        customer_payload,
    )
