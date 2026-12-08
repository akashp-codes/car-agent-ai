import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import secrets

import bcrypt
from fastapi import Cookie, Depends, Header, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.database.session import get_db
from app.models.admin_session import AdminSession
from app.models.admin_user import AdminUser
from app.models.customer import Customer

logger = logging.getLogger(__name__)

_api_key_header = APIKeyHeader(name="X-Admin-Key", auto_error=False)
_customer_token_header = APIKeyHeader(name="X-Customer-Token", auto_error=False)
_bearer_scheme = HTTPBearer(auto_error=False)

_DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(32)
_warned_ephemeral_secret = False
_DUMMY_BCRYPT_HASH = bcrypt.hashpw(b"car-agent-dummy-password-check", bcrypt.gensalt()).decode(
    "utf-8"
)
_SAFE_HTTP_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class AuthActor:
    """Authenticated principal resolved for a request."""

    kind: str  # "admin" or "customer"
    customer: Customer | None = None
    admin_user: AdminUser | None = None
    admin_session: AdminSession | None = None
    via_api_key: bool = False


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_signing_secret() -> bytes:
    global _warned_ephemeral_secret
    configured = (settings.auth_secret_key or "").strip()
    if configured:
        return configured.encode("utf-8")

    if settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication signing key is not configured.",
        )

    if not _warned_ephemeral_secret:
        logger.warning(
            "AUTH_SECRET_KEY is not set; using ephemeral per-process secret in %s mode.",
            settings.app_env,
        )
        _warned_ephemeral_secret = True
    return _DEV_EPHEMERAL_SECRET.encode("utf-8")


def hash_password(plain_password: str) -> str:
    """Hash a password securely using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def dummy_password_check(plain_password: str) -> None:
    """Run a constant-cost bcrypt check when a username does not exist."""
    verify_password(plain_password, _DUMMY_BCRYPT_HASH)


def hash_token(raw_token: str) -> str:
    """Return a SHA-256 hex digest for storing session/CSRF tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def create_customer_session_token(
    customer_id: int,
    ttl_seconds: int | None = None,
) -> tuple[str, int]:
    """Issue an HMAC-SHA256 signed, short-lived customer session token."""
    ttl = ttl_seconds if ttl_seconds is not None else max(60, int(settings.customer_session_ttl_seconds))
    now_ts = int(_utc_now().timestamp())
    header = {"alg": "HS256", "typ": "CST"}
    payload = {
        "sub": customer_id,
        "typ": "customer",
        "iat": now_ts,
        "exp": now_ts + ttl,
        "jti": secrets.token_hex(12),
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    sig = hmac.new(_get_signing_secret(), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}", ttl


def verify_customer_session_token(token: str) -> int:
    """Validate signature, type, and expiration of a customer session token and return customer_id."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid customer session token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(_get_signing_secret(), signing_input, hashlib.sha256).digest()

    try:
        provided_sig = _b64url_decode(sig_b64)
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid customer session token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid customer session token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("typ") != "customer" or not isinstance(payload.get("sub"), int):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid customer session token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    exp = payload.get("exp")
    if not isinstance(exp, int) or int(_utc_now().timestamp()) >= exp:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Customer session has expired. Please start a new session.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return payload["sub"]


def _resolve_customer_from_token(db: Session, token: str) -> Customer:
    customer_id = verify_customer_session_token(token)
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Customer session is no longer valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return customer


def _resolve_admin_from_session_cookie(
    request: Request,
    db: Session,
    session_cookie: str,
    csrf_header: str | None,
) -> AuthActor:
    session_record = db.scalar(
        select(AdminSession)
        .options(joinedload(AdminSession.admin_user))
        .where(AdminSession.token_hash == hash_token(session_cookie))
    )
    if session_record is None or session_record.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin session is invalid or has been logged out.",
        )

    if _as_utc(session_record.expires_at) <= _utc_now():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin session has expired. Please sign in again.",
        )

    admin_user = session_record.admin_user
    if admin_user is None or not admin_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin account is inactive or unavailable.",
        )

    if request.method.upper() not in _SAFE_HTTP_METHODS:
        if not csrf_header or not secrets.compare_digest(
            hash_token(csrf_header.strip()),
            session_record.csrf_token_hash,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing or invalid CSRF token.",
            )

    return AuthActor(
        kind="admin",
        admin_user=admin_user,
        admin_session=session_record,
        via_api_key=False,
    )


def require_customer_session(
    db: Session = Depends(get_db),
    customer_header: str | None = Security(_customer_token_header),
    bearer: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> Customer:
    """Require a valid signed customer session token and return the Customer record."""
    raw_token = customer_header or (bearer.credentials if bearer else None)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Customer authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _resolve_customer_from_token(db, raw_token)


def require_admin_access(
    request: Request,
    db: Session = Depends(get_db),
    api_key: str | None = Security(_api_key_header),
    bearer: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    admin_session_cookie: str | None = Cookie(default=None, alias=settings.admin_cookie_name),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> AuthActor:
    """Protect administrative and PII endpoints via admin cookie session (+CSRF) or ADMIN_API_KEY."""
    configured_key = (settings.admin_api_key or "").strip()

    # 1. Trusted server-to-server API key (X-Admin-Key or Bearer <ADMIN_API_KEY>)
    provided_key = api_key or (bearer.credentials if bearer else None)
    if provided_key:
        if configured_key and secrets.compare_digest(provided_key.strip(), configured_key):
            return AuthActor(kind="admin", via_api_key=True)
        # If an X-Admin-Key was explicitly sent and didn't match, reject as 403.
        if api_key is not None or not admin_session_cookie:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid administrative credentials.",
            )

    # 2. Browser HttpOnly session cookie + CSRF check on state-changing methods
    if admin_session_cookie:
        return _resolve_admin_from_session_cookie(request, db, admin_session_cookie, csrf_header)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Administrative authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_admin_or_customer(
    request: Request,
    db: Session = Depends(get_db),
    api_key: str | None = Security(_api_key_header),
    customer_header: str | None = Security(_customer_token_header),
    bearer: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    admin_session_cookie: str | None = Cookie(default=None, alias=settings.admin_cookie_name),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> AuthActor:
    """Authenticate either an admin (cookie/API key) or a customer (signed session token)."""
    configured_key = (settings.admin_api_key or "").strip()

    if api_key is not None:
        if configured_key and secrets.compare_digest(api_key.strip(), configured_key):
            return AuthActor(kind="admin", via_api_key=True)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid administrative credentials.",
        )

    if admin_session_cookie:
        return _resolve_admin_from_session_cookie(request, db, admin_session_cookie, csrf_header)

    if customer_header:
        customer = _resolve_customer_from_token(db, customer_header)
        return AuthActor(kind="customer", customer=customer)

    if bearer and bearer.credentials:
        token = bearer.credentials.strip()
        if configured_key and secrets.compare_digest(token, configured_key):
            return AuthActor(kind="admin", via_api_key=True)
        customer = _resolve_customer_from_token(db, token)
        return AuthActor(kind="customer", customer=customer)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )
