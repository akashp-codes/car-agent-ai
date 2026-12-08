from fastapi.testclient import TestClient


def test_create_and_retrieve_customer(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    payload = {
        "name": "Aarav Sharma",
        "email": "Aarav.Sharma@Example.com",
        "phone": "+91 98765-43210",
    }
    create_resp = client.post("/api/customers", json=payload, headers=admin_headers)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["id"] > 0
    assert created["name"] == "Aarav Sharma"
    assert created["email"] == "aarav.sharma@example.com"
    assert created["phone"] == "+919876543210"

    get_resp = client.get(f"/api/customers/{created['id']}", headers=admin_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["email"] == "aarav.sharma@example.com"

    list_resp = client.get("/api/customers", headers=admin_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


def test_update_customer(client: TestClient, admin_headers: dict[str, str]) -> None:
    create_resp = client.post(
        "/api/customers",
        json={"name": "Neha Verma", "email": "neha@example.com", "phone": "9876501234"},
        headers=admin_headers,
    )
    customer_id = create_resp.json()["id"]

    update_resp = client.put(
        f"/api/customers/{customer_id}",
        json={"name": "Neha K. Verma", "phone": "+919876501235"},
        headers=admin_headers,
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["name"] == "Neha K. Verma"
    assert updated["phone"] == "+919876501235"
    assert updated["email"] == "neha@example.com"


def test_duplicate_customer_email_rejected(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    first = client.post(
        "/api/customers",
        json={"name": "User One", "email": "dup@example.com", "phone": "9111111111"},
        headers=admin_headers,
    )
    assert first.status_code == 201

    duplicate = client.post(
        "/api/customers",
        json={"name": "User Two", "email": "DUP@example.com", "phone": "9222222222"},
        headers=admin_headers,
    )
    assert duplicate.status_code == 409
    assert "already exists" in duplicate.json()["detail"]


def test_multiple_customers_without_email_allowed(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    r1 = client.post(
        "/api/customers",
        json={"name": "Walkin One", "phone": "9111111111"},
        headers=admin_headers,
    )
    r2 = client.post(
        "/api/customers",
        json={"name": "Walkin Two", "phone": "9222222222"},
        headers=admin_headers,
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["email"] is None
    assert r2.json()["email"] is None


def test_customer_invalid_input_and_missing_fields(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    bad_email = client.post(
        "/api/customers",
        json={"name": "Test User", "email": "not-an-email", "phone": "9876543210"},
        headers=admin_headers,
    )
    assert bad_email.status_code == 422

    bad_phone = client.post(
        "/api/customers",
        json={"name": "Test User", "email": "valid@example.com", "phone": "12345"},
        headers=admin_headers,
    )
    assert bad_phone.status_code == 422

    missing_fields = client.post(
        "/api/customers", json={"email": "only@example.com"}, headers=admin_headers
    )
    assert missing_fields.status_code == 422

    not_found = client.get("/api/customers/9999", headers=admin_headers)
    assert not_found.status_code == 404
