
from collections.abc import Generator
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.core.rate_limiter import rate_limiter  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import get_db  # noqa: E402
import app.models  # noqa: E402, F401
from app.main import app as fastapi_app  # noqa: E402

SQLALCHEMY_TEST_DATABASE_URL = "sqlite://"

test_engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(test_engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine,
    class_=Session,
)


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> Generator[None, None, None]:
    """Ensure deterministic, isolated rate-limit state for every test."""
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide a clean SQLite test database session per test."""
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test session."""

    def _override_get_db() -> Generator[Session, None, None]:
        try:
            yield db_session
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def admin_headers(monkeypatch) -> dict[str, str]:
    """Configure an isolated test ADMIN_API_KEY and return trusted admin headers."""
    monkeypatch.setattr(settings, "admin_api_key", "test-suite-admin-key")
    return {"X-Admin-Key": "test-suite-admin-key"}


@pytest.fixture()
def customer_headers(
    client: TestClient,
    monkeypatch,
) -> dict[str, str]:
    """Create a test customer session using OTP authentication."""

    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "otp_mock_sms_enabled", True)
    monkeypatch.setattr(
        settings,
        "auth_secret_key",
        "test-suite-otp-secret-key-at-least-32-characters",
    )

    customer_data = {
        "name": "Test Customer",
        "phone": "9876543210",
        "email": "test.customer@example.com",
    }

    otp_response = client.post(
        "/api/auth/customer/request-otp",
        json=customer_data,
    )
    assert otp_response.status_code == 200, otp_response.text

    otp_data = otp_response.json()
    development_otp = otp_data["development_otp"]

    verify_response = client.post(
        "/api/auth/customer/verify-otp",
        json={
            **customer_data,
            "challenge_id": otp_data["challenge_id"],
            "otp": development_otp,
        },
    )
    assert verify_response.status_code == 200, verify_response.text

    token = verify_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
