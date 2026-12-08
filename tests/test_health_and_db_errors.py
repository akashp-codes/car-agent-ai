from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.database import session as db_session_module
from app.main import app


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Car Agent AI Backend",
        "message": "Backend is running",
    }


def test_database_connection_failure_returns_503(monkeypatch) -> None:
    """Verify get_db returns 503 without leaking credentials when DB connection fails."""

    class FailingSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

        def rollback(self):
            pass

        def close(self):
            pass

    app.dependency_overrides.clear()
    monkeypatch.setattr(db_session_module, "SessionLocal", lambda: FailingSession())

    with TestClient(app) as raw_client:
        response = raw_client.get("/api/customers")

    assert response.status_code == 503
    body = response.json()
    assert "Database connection unavailable" in body["detail"]
    assert "postgresql://" not in body["detail"]


def test_swagger_docs_and_openapi_schema(client: TestClient) -> None:
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200

    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    schema = schema_resp.json()
    tag_names = {tag["name"] for tag in schema.get("tags", [])}
    assert {
        "Health",
        "Customers",
        "Conversations",
        "Messages",
        "Service Requests",
        "Test Drive Requests",
        "Complaints",
    }.issubset(tag_names)
