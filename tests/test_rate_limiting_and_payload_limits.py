from datetime import date, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api import chat as chat_module
from app.core.config import settings
from app.core.rate_limiter import get_client_ip


def _future_date(days: int = 3) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_chat_rate_limit_allows_within_and_blocks_excess(
    client: TestClient, monkeypatch, customer_headers: dict[str, str]
) -> None:
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_chat_max_requests", 3)
    monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)
    monkeypatch.setattr(
        chat_module.sales_agent,
        "invoke",
        lambda state: {"question": state["question"], "answer": "Mocked sales answer"},
    )

    for idx in range(3):
        resp = client.post(
            "/api/chat",
            json={"question": f"Price of Harrier? {idx}"},
            headers=customer_headers,
        )
        assert resp.status_code == 200
        assert resp.headers.get("X-RateLimit-Limit") == "3"
        assert resp.headers.get("X-RateLimit-Remaining") == str(2 - idx)

    blocked = client.post(
        "/api/chat", json={"question": "One too many"}, headers=customer_headers
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert blocked.headers.get("X-RateLimit-Remaining") == "0"
    assert "retry after" in blocked.json()["detail"].lower()


def test_write_endpoints_rate_limited_independently_from_chat(
    client: TestClient,
    monkeypatch,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
) -> None:
    # customer_headers fixture used 1 write on /api/auth/customer/session; reset for clean count
    from app.core.rate_limiter import rate_limiter

    rate_limiter.reset()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_chat_max_requests", 2)
    monkeypatch.setattr(settings, "rate_limit_write_max_requests", 2)
    monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)

    r1 = client.post(
        "/api/customers",
        json={"name": "User One", "phone": "9876543210"},
        headers=admin_headers,
    )
    r2 = client.post(
        "/api/conversations",
        json={"session_id": "sess_rl_01"},
        headers=customer_headers,
    )
    assert r1.status_code == 201
    assert r2.status_code == 201

    # Third write request across public POST write endpoints hits 429
    r3 = client.post(
        "/api/complaints",
        json={
            "customer_name": "User One",
            "phone": "9876543210",
            "subject": "Delayed pickup",
            "description": "Vehicle pickup is delayed by two hours.",
        },
        headers=customer_headers,
    )
    assert r3.status_code == 429
    assert "retry after" in r3.json()["detail"].lower()

    # Chat bucket is independent of write bucket
    monkeypatch.setattr(
        chat_module.sales_agent,
        "invoke",
        lambda state: {"question": state["question"], "answer": "Ok"},
    )
    chat_ok = client.post(
        "/api/chat",
        json={"question": "Compare Tata Nexon variants"},
        headers=customer_headers,
    )
    assert chat_ok.status_code == 200


def test_all_booking_and_message_post_routes_enforce_write_limit(
    client: TestClient, monkeypatch, customer_headers: dict[str, str]
) -> None:
    from app.core.rate_limiter import rate_limiter

    rate_limiter.reset()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_write_max_requests", 1)
    monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)

    conv = client.post(
        "/api/conversations",
        json={"session_id": "sess_rl_msg"},
        headers=customer_headers,
    )
    assert conv.status_code == 201

    # Second write hits 429 on /api/messages, /api/service-requests, /api/test-drive-requests
    assert (
        client.post(
            "/api/messages",
            json={"conversation_id": 1, "sender": "customer", "message": "Hi"},
            headers=customer_headers,
        ).status_code
        == 429
    )
    assert (
        client.post(
            "/api/service-requests",
            json={
                "customer_name": "Priya",
                "phone": "9876543210",
                "vehicle_model": "Tata Harrier",
                "registration_number": "MH12AB1234",
                "service_type": "Maintenance",
                "preferred_date": _future_date(),
            },
            headers=customer_headers,
        ).status_code
        == 429
    )
    assert (
        client.post(
            "/api/test-drive-requests",
            json={
                "customer_name": "Rohan",
                "phone": "9876543210",
                "vehicle_model": "Tata Curvv.ev",
                "preferred_date": _future_date(),
                "preferred_location": "Pune",
            },
            headers=customer_headers,
        ).status_code
        == 429
    )


def test_spoofed_forwarded_for_ignored_when_proxy_untrusted(
    client: TestClient, monkeypatch, customer_headers: dict[str, str]
) -> None:
    from app.core.rate_limiter import rate_limiter

    rate_limiter.reset()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_write_max_requests", 2)
    monkeypatch.setattr(settings, "trust_proxy_headers", False)

    # Attacker tries rotating X-Forwarded-For to bypass the limit
    assert (
        client.post(
            "/api/conversations",
            json={"session_id": "sess_spoof_1"},
            headers={**customer_headers, "X-Forwarded-For": "198.51.100.1"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/conversations",
            json={"session_id": "sess_spoof_2"},
            headers={**customer_headers, "X-Forwarded-For": "198.51.100.2"},
        ).status_code
        == 201
    )
    blocked = client.post(
        "/api/conversations",
        json={"session_id": "sess_spoof_3"},
        headers={**customer_headers, "X-Forwarded-For": "198.51.100.3"},
    )
    assert blocked.status_code == 429


def test_get_client_ip_respects_trusted_proxy_only(monkeypatch) -> None:
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "trusted_proxy_ips", "127.0.0.1,10.0.0.0/8")

    trusted_req = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"x-forwarded-for": "203.0.113.9, 127.0.0.1"},
    )
    assert get_client_ip(trusted_req) == "203.0.113.9"

    untrusted_req = SimpleNamespace(
        client=SimpleNamespace(host="192.0.2.50"),
        headers={"x-forwarded-for": "203.0.113.9"},
    )
    assert get_client_ip(untrusted_req) == "192.0.2.50"

    invalid_xff_req = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"x-forwarded-for": "not-an-ip"},
    )
    assert get_client_ip(invalid_xff_req) == "127.0.0.1"


def test_request_body_size_limit_returns_413_for_oversized_payloads(
    client: TestClient, monkeypatch, customer_headers: dict[str, str]
) -> None:
    monkeypatch.setattr(settings, "max_request_body_bytes", 256)

    small = client.post(
        "/api/conversations",
        json={"session_id": "sess_small_ok"},
        headers=customer_headers,
    )
    assert small.status_code == 201

    oversized = client.post(
        "/api/conversations",
        json={"session_id": "sess_big", "title": "A" * 500},
        headers=customer_headers,
    )
    assert oversized.status_code == 413
    assert "too large" in oversized.json()["detail"].lower()

    # Streamed/chunked body without Content-Length also returns 413
    def chunk_stream():
        yield b'{"session_id":"sess_stream","title":"'
        yield b"X" * 300
        yield b'"}'

    streamed_oversized = client.post(
        "/api/conversations",
        content=chunk_stream(),
        headers={**customer_headers, "Content-Type": "application/json"},
    )
    assert streamed_oversized.status_code == 413

    bad_len = client.post(
        "/api/conversations",
        content=b"{}",
        headers={
            **customer_headers,
            "Content-Type": "application/json",
            "Content-Length": "abc",
        },
    )
    assert bad_len.status_code == 400


def test_normal_customer_workflow_and_admin_auth_work_together(
    client: TestClient, monkeypatch, customer_headers: dict[str, str]
) -> None:
    monkeypatch.setattr(settings, "admin_api_key", "prod-admin-key-xyz")

    conv = client.post(
        "/api/conversations",
        json={"session_id": "sess_normal_flow_01"},
        headers=customer_headers,
    ).json()

    # Full 8-step service booking via /api/chat stays comfortably within default limits
    turns = [
        "I want to book a service appointment",
        "Priya Nair",
        "+919820098200",
        "Tata Harrier",
        "MH12AB1234",
        "Periodic Maintenance",
        _future_date(5),
        "Yes",
    ]
    last_data = None
    for text in turns:
        resp = client.post(
            "/api/chat",
            json={"question": text, "conversation_id": conv["id"]},
            headers=customer_headers,
        )
        assert resp.status_code == 200
        last_data = resp.json()

    req_id = last_data["service_request_id"]
    assert req_id is not None

    # Admin status update still requires valid admin credentials
    assert (
        client.patch(
            f"/api/service-requests/{req_id}/status",
            json={"status": "confirmed"},
        ).status_code
        == 401
    )
    admin_resp = client.patch(
        f"/api/service-requests/{req_id}/status",
        json={"status": "confirmed"},
        headers={"X-Admin-Key": "prod-admin-key-xyz"},
    )
    assert admin_resp.status_code == 200
    assert admin_resp.json()["status"] == "confirmed"
