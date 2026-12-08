from datetime import datetime, timedelta, timezone
import secrets

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_customer_session_token,
    dummy_password_check,
    hash_token,
    verify_password,
)
from app.models.admin_session import AdminSession
from app.models.admin_user import AdminUser
from app.models.customer import Customer
from app.schemas.auth import CustomerSessionRequest
from app.services.common import commit_and_refresh


def establish_customer_session(
    db: Session,
    payload: CustomerSessionRequest,
) -> tuple[Customer, str, int]:
    """Identify or create a customer and issue a short-lived signed session token."""
    customer: Customer | None = None

    if payload.email is not None:
        existing_by_email = db.scalar(
            select(Customer).where(Customer.email == payload.email)
        )
        if existing_by_email is not None:
            if existing_by_email.phone != payload.phone:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Provided details do not match an existing customer profile.",
                )
            customer = existing_by_email
        else:
            existing_by_phone = db.scalar(
                select(Customer)
                .where(Customer.phone == payload.phone, Customer.email.is_(None))
                .order_by(Customer.id.desc())
            )
            if existing_by_phone is not None:
                existing_by_phone.email = payload.email
                existing_by_phone.name = payload.name
                customer = commit_and_refresh(
                    db,
                    existing_by_phone,
                    conflict_detail="Customer email already exists.",
                )
    else:
        customer = db.scalar(
            select(Customer)
            .where(Customer.phone == payload.phone)
            .order_by(Customer.id.desc())
        )

    if customer is None:
        customer = Customer(
            name=payload.name,
            email=payload.email,
            phone=payload.phone,
        )
        db.add(customer)
        customer = commit_and_refresh(
            db,
            customer,
            conflict_detail="Customer email already exists.",
        )

    token, expires_in = create_customer_session_token(customer.id)
    return customer, token, expires_in


def authenticate_admin(
    db: Session,
    username: str,
    password: str,
) -> tuple[AdminUser, str, str, int]:
    """Authenticate an administrator and create a persistent, revocable AdminSession."""
    normalized_username = username.strip().lower()
    admin_user = db.scalar(
        select(AdminUser).where(AdminUser.username == normalized_username)
    )

    # Optional env-configured bcrypt hash bootstrap (never plaintext password)
    if (
        admin_user is None
        and settings.admin_username
        and settings.admin_password_hash
        and normalized_username == settings.admin_username.strip().lower()
    ):
        if verify_password(password, settings.admin_password_hash.strip()):
            admin_user = AdminUser(
                username=normalized_username,
                password_hash=settings.admin_password_hash.strip(),
                full_name="Administrator",
                is_active=True,
            )
            db.add(admin_user)
            admin_user = commit_and_refresh(
                db,
                admin_user,
                conflict_detail="Admin username already exists.",
            )

    if admin_user is None or not admin_user.is_active:
        dummy_password_check(password)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    if not verify_password(password, admin_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    ttl = max(60, int(settings.admin_session_ttl_seconds))
    raw_session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)

    session_record = AdminSession(
        admin_user_id=admin_user.id,
        token_hash=hash_token(raw_session_token),
        csrf_token_hash=hash_token(csrf_token),
        expires_at=expires_at,
    )
    db.add(session_record)
    db.commit()

    return admin_user, raw_session_token, csrf_token, ttl


def revoke_admin_session(db: Session, session_record: AdminSession) -> None:
    """Revoke an active admin session on logout."""
    session_record.revoked_at = datetime.now(timezone.utc)
    db.commit()
