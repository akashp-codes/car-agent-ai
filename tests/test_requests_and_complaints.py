from datetime import date, timedelta

from fastapi.testclient import TestClient


def _future_date(days: int = 3) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _past_date(days: int = 3) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def test_service_request_lifecycle(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    create_resp = client.post(
        "/api/service-requests",
        json={
            "customer_name": "Priya Nair",
            "phone": "+919820098200",
            "vehicle_model": "Tata Harrier",
            "registration_number": "mh12ab1234",
            "service_type": "Periodic Maintenance",
            "preferred_date": _future_date(5),
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    data = create_resp.json()
    assert data["status"] == "pending"
    assert data["registration_number"] == "MH12AB1234"

    get_resp = client.get(f"/api/service-requests/{data['id']}", headers=admin_headers)
    assert get_resp.status_code == 200

    patch_resp = client.patch(
        f"/api/service-requests/{data['id']}/status",
        json={"status": "confirmed"},
        headers=admin_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "confirmed"

    bad_status = client.patch(
        f"/api/service-requests/{data['id']}/status",
        json={"status": "unknown_status"},
        headers=admin_headers,
    )
    assert bad_status.status_code == 422


def test_test_drive_request_creation_and_validation(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    create_resp = client.post(
        "/api/test-drive-requests",
        json={
            "customer_name": "Rohan Kulkarni",
            "phone": "9876543210",
            "vehicle_model": "Tata Curvv.ev",
            "preferred_date": _future_date(2),
            "preferred_location": "Pune Baner Showroom",
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["status"] == "pending"

    list_resp = client.get("/api/test-drive-requests", headers=admin_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    get_resp = client.get(
        f"/api/test-drive-requests/{created['id']}", headers=admin_headers
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["vehicle_model"] == "Tata Curvv.ev"

    past_resp = client.post(
        "/api/test-drive-requests",
        json={
            "customer_name": "Rohan Kulkarni",
            "phone": "9876543210",
            "vehicle_model": "Tata Curvv.ev",
            "preferred_date": _past_date(2),
            "preferred_location": "Pune Baner Showroom",
        },
        headers=admin_headers,
    )
    assert past_resp.status_code == 422


def test_complaint_registration_and_status_update(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    create_resp = client.post(
        "/api/complaints",
        json={
            "customer_name": "Meera Iyer",
            "phone": "+919900112233",
            "subject": "Delayed service delivery",
            "description": "Vehicle pickup was scheduled for 5 PM but update is still pending.",
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    complaint = create_resp.json()
    assert complaint["status"] == "open"

    patch_resp = client.patch(
        f"/api/complaints/{complaint['id']}/status",
        json={"status": "resolved"},
        headers=admin_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "resolved"

    missing_fields = client.post(
        "/api/complaints",
        json={"customer_name": "Meera Iyer", "phone": "9900112233"},
        headers=admin_headers,
    )
    assert missing_fields.status_code == 422
