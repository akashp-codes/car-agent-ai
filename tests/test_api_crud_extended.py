from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services import (
    complaint_service,
    conversation_service,
    customer_service,
    message_service,
    service_request_service,
    test_drive_service,
)


def _future_date(days: int = 4) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_customer_update_conflicts_and_not_found(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    c1 = client.post(
        "/api/customers",
        json={"name": "User A", "email": "a@example.com", "phone": "9876543210"},
        headers=admin_headers,
    ).json()
    c2 = client.post(
        "/api/customers",
        json={"name": "User B", "email": "b@example.com", "phone": "9876543211"},
        headers=admin_headers,
    ).json()

    conflict = client.put(
        f"/api/customers/{c2['id']}",
        json={"email": "a@example.com"},
        headers=admin_headers,
    )
    assert conflict.status_code == 409

    missing = client.put(
        "/api/customers/99999", json={"name": "Ghost"}, headers=admin_headers
    )
    assert missing.status_code == 404

    paginated = client.get("/api/customers?skip=1&limit=1", headers=admin_headers)
    assert paginated.status_code == 200
    assert len(paginated.json()) == 1

    customer_service.delete_customer(db_session, c1["id"])
    assert client.get(f"/api/customers/{c1['id']}", headers=admin_headers).status_code == 404


def test_conversations_and_messages_extended(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    customer = client.post(
        "/api/customers",
        json={"name": "Karan", "email": "karan@example.com", "phone": "9988776655"},
        headers=admin_headers,
    ).json()

    missing_cust = client.post(
        "/api/conversations",
        json={"customer_id": 99999, "session_id": "sess_missing_cust"},
        headers=admin_headers,
    )
    assert missing_cust.status_code == 404

    conv = client.post(
        "/api/conversations",
        json={"customer_id": customer["id"], "session_id": "sess_filter_01"},
        headers=admin_headers,
    ).json()
    client.post(
        "/api/conversations", json={"session_id": "sess_filter_02"}, headers=admin_headers
    )

    filtered = client.get(
        f"/api/conversations?customer_id={customer['id']}", headers=admin_headers
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["id"] == conv["id"]

    assert client.get("/api/conversations/99999", headers=admin_headers).status_code == 404
    assert (
        client.get("/api/conversations/99999/messages", headers=admin_headers).status_code
        == 404
    )
    assert client.get("/api/messages/99999", headers=admin_headers).status_code == 404

    msg = client.post(
        "/api/messages",
        json={"conversation_id": conv["id"], "sender": "customer", "message": "Hi"},
        headers=admin_headers,
    ).json()

    message_service.delete_message(db_session, msg["id"])
    assert client.get(f"/api/messages/{msg['id']}", headers=admin_headers).status_code == 404

    conversation_service.delete_conversation(db_session, conv["id"])
    assert (
        client.get(f"/api/conversations/{conv['id']}", headers=admin_headers).status_code
        == 404
    )


def test_service_requests_extended_and_filters(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    bad_cust = client.post(
        "/api/service-requests",
        json={
            "customer_id": 99999,
            "customer_name": "Priya",
            "phone": "9876543210",
            "vehicle_model": "Tata Nexon",
            "registration_number": "MH12AB1234",
            "service_type": "Oil Change",
            "preferred_date": _future_date(),
        },
        headers=admin_headers,
    )
    assert bad_cust.status_code == 404

    created = client.post(
        "/api/service-requests",
        json={
            "customer_name": "Priya",
            "phone": "9876543210",
            "vehicle_model": "Tata Nexon",
            "registration_number": "MH12AB1234",
            "service_type": "Oil Change",
            "preferred_date": _future_date(),
        },
        headers=admin_headers,
    ).json()

    assert (
        client.get("/api/service-requests?status=pending", headers=admin_headers).json()[0][
            "id"
        ]
        == created["id"]
    )
    assert (
        client.get("/api/service-requests?status=completed", headers=admin_headers).json()
        == []
    )
    assert client.get("/api/service-requests/99999", headers=admin_headers).status_code == 404
    assert (
        client.patch(
            "/api/service-requests/99999/status",
            json={"status": "confirmed"},
            headers=admin_headers,
        ).status_code
        == 404
    )

    service_request_service.delete_service_request(db_session, created["id"])
    assert (
        client.get(f"/api/service-requests/{created['id']}", headers=admin_headers).status_code
        == 404
    )


def test_test_drive_requests_status_update_filters_and_errors(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    bad_cust = client.post(
        "/api/test-drive-requests",
        json={
            "customer_id": 99999,
            "customer_name": "Rohan",
            "phone": "9876543210",
            "vehicle_model": "Tata Curvv.ev",
            "preferred_date": _future_date(),
            "preferred_location": "Pune Baner",
        },
        headers=admin_headers,
    )
    assert bad_cust.status_code == 404

    created = client.post(
        "/api/test-drive-requests",
        json={
            "customer_name": "Rohan",
            "phone": "9876543210",
            "vehicle_model": "Tata Curvv.ev",
            "preferred_date": _future_date(),
            "preferred_location": "Pune Baner",
        },
        headers=admin_headers,
    ).json()

    patch_resp = client.patch(
        f"/api/test-drive-requests/{created['id']}/status",
        json={"status": "confirmed"},
        headers=admin_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "confirmed"

    bad_status = client.patch(
        f"/api/test-drive-requests/{created['id']}/status",
        json={"status": "invalid_status"},
        headers=admin_headers,
    )
    assert bad_status.status_code == 422

    assert (
        client.get(
            "/api/test-drive-requests?status=confirmed", headers=admin_headers
        ).json()[0]["id"]
        == created["id"]
    )
    assert (
        client.get("/api/test-drive-requests?status=pending", headers=admin_headers).json()
        == []
    )
    assert (
        client.get("/api/test-drive-requests/99999", headers=admin_headers).status_code == 404
    )
    assert (
        client.patch(
            "/api/test-drive-requests/99999/status",
            json={"status": "completed"},
            headers=admin_headers,
        ).status_code
        == 404
    )

    test_drive_service.delete_test_drive_request(db_session, created["id"])
    assert (
        client.get(
            f"/api/test-drive-requests/{created['id']}", headers=admin_headers
        ).status_code
        == 404
    )


def test_complaints_extended_and_filters(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    bad_cust = client.post(
        "/api/complaints",
        json={
            "customer_id": 99999,
            "customer_name": "Meera",
            "phone": "9876543210",
            "subject": "Delayed delivery",
            "description": "Waiting since yesterday evening.",
        },
        headers=admin_headers,
    )
    assert bad_cust.status_code == 404

    created = client.post(
        "/api/complaints",
        json={
            "customer_name": "Meera",
            "phone": "9876543210",
            "subject": "Delayed delivery",
            "description": "Waiting since yesterday evening.",
        },
        headers=admin_headers,
    ).json()

    got = client.get(f"/api/complaints/{created['id']}", headers=admin_headers)
    assert got.status_code == 200
    assert got.json()["subject"] == "Delayed delivery"

    assert (
        client.get("/api/complaints?status=open", headers=admin_headers).json()[0]["id"]
        == created["id"]
    )
    assert client.get("/api/complaints?status=closed", headers=admin_headers).json() == []
    assert client.get("/api/complaints/99999", headers=admin_headers).status_code == 404
    assert (
        client.patch(
            "/api/complaints/99999/status",
            json={"status": "in_progress"},
            headers=admin_headers,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/complaints/{created['id']}/status",
            json={"status": "invalid"},
            headers=admin_headers,
        ).status_code
        == 422
    )

    complaint_service.delete_complaint(db_session, created["id"])
    assert client.get(f"/api/complaints/{created['id']}", headers=admin_headers).status_code == 404
