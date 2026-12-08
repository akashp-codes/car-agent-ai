
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.api import chat as chat_module
from app.core.config import settings


def _future_date(days: int = 3) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _create_customer_auth(
    client: TestClient,
    monkeypatch,
) -> dict[str, str]:
    """Authenticate a test customer using development OTP."""

    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "otp_mock_sms_enabled", True)
    monkeypatch.setattr(
        settings,
        "auth_secret_key",
        "test-suite-otp-secret-key-at-least-32-characters",
    )

    customer_data = {
        "name": "Test Buyer",
        "phone": "9876543210",
    }

    otp_response = client.post(
        "/api/auth/customer/request-otp",
        json=customer_data,
    )
    assert otp_response.status_code == 200, (
        f"OTP request failed: {otp_response.status_code} "
        f"{otp_response.text}"
    )

    otp_data = otp_response.json()

    verify_response = client.post(
        "/api/auth/customer/verify-otp",
        json={
            **customer_data,
            "challenge_id": otp_data["challenge_id"],
            "otp": otp_data["development_otp"],
        },
    )
    assert verify_response.status_code == 200, (
        f"OTP verification failed: {verify_response.status_code} "
        f"{verify_response.text}"
    )

    token = verify_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_conversation(
    client: TestClient,
    session_id: str,
    monkeypatch,
) -> tuple[int, dict[str, str]]:
    headers = _create_customer_auth(client, monkeypatch)

    conv_response = client.post(
        "/api/conversations",
        json={"session_id": session_id},
        headers=headers,
    )

    assert conv_response.status_code == 201, (
        f"Conversation creation failed: {conv_response.status_code} "
        f"{conv_response.text}"
    )

    return conv_response.json()["id"], headers


def test_chat_validation_and_missing_conversation(
    client: TestClient,
    customer_headers: dict[str, str],
    monkeypatch,
) -> None:
    blank = client.post(
        "/api/chat",
        json={"question": "   "},
        headers=customer_headers,
    )
    assert blank.status_code == 422

    conv_id, headers = _create_conversation(
        client,
        "sess_chat_blank",
        monkeypatch,
    )

    blank_with_conv = client.post(
        "/api/chat",
        json={
            "question": "   ",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert blank_with_conv.status_code == 422

    missing_conv = client.post(
        "/api/chat",
        json={
            "question": "What is the price of Tata Harrier?",
            "conversation_id": 99999,
        },
        headers=customer_headers,
    )
    assert missing_conv.status_code == 404


def test_chat_routes_to_knowledge_sales_and_service_agents(
    client: TestClient,
    monkeypatch,
) -> None:
    conv_id, headers = _create_conversation(
        client, "sess_chat_routing", monkeypatch
    )

    monkeypatch.setattr(
        chat_module,
        "generate_rag_answer",
        lambda q: {
            "answer": f"Mocked RAG answer for: {q}",
            "sources": [
                {"document": "harrier_brochure_2025.pdf", "page": 20}
            ],
        },
    )
    monkeypatch.setattr(
        chat_module.sales_agent,
        "invoke",
        lambda state: {
            "question": state["question"],
            "answer": "Mocked sales reply",
        },
    )
    monkeypatch.setattr(
        chat_module.service_agent,
        "invoke",
        lambda state: {
            "question": state["question"],
            "answer": "Mocked service reply",
        },
    )

    rag_resp = client.post(
        "/api/chat",
        json={
            "question": "What is the petrol engine specification of Tata Harrier?",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert rag_resp.status_code == 200
    rag_data = rag_resp.json()
    assert rag_data["selected_agent"] == "knowledge"
    assert rag_data["sources"] == [
        {"document": "harrier_brochure_2025.pdf", "page": 20}
    ]

    sales_resp = client.post(
        "/api/chat",
        json={
            "question": "Compare Tata Harrier variants.",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert sales_resp.status_code == 200
    assert sales_resp.json()["selected_agent"] == "sales"
    assert sales_resp.json()["answer"] == "Mocked sales reply"

    service_resp = client.post(
        "/api/chat",
        json={
            "question": "My car is overheating.",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert service_resp.status_code == 200
    assert service_resp.json()["selected_agent"] == "service"
    assert service_resp.json()["answer"] == "Mocked service reply"

    msgs = client.get(
        f"/api/conversations/{conv_id}/messages",
        headers=headers,
    ).json()
    assert len(msgs) == 6
    assert [m["sender"] for m in msgs] == [
        "customer",
        "assistant",
        "customer",
        "assistant",
        "customer",
        "assistant",
    ]


def test_chat_booking_and_complaint_require_conversation(
    client: TestClient,
    customer_headers: dict[str, str],
) -> None:
    for prompt, expected_agent in [
        ("I want to book a service appointment.", "service"),
        ("I want to book a test drive.", "service"),
        ("I want to register a complaint.", "service"),
    ]:
        resp = client.post(
            "/api/chat",
            json={"question": prompt},
            headers=customer_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["selected_agent"] == expected_agent
        assert "create a conversation first" in body["answer"].lower()


def test_chat_service_booking_full_workflow_and_validation(
    client: TestClient,
    monkeypatch,
) -> None:
    conv_id, headers = _create_conversation(
        client, "sess_chat_service_flow", monkeypatch
    )

    r1 = client.post(
        "/api/chat",
        json={
            "question": "I want to book a service appointment",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert r1.status_code == 200
    assert "full name" in r1.json()["answer"].lower()

    bad_name = client.post(
        "/api/chat",
        json={"question": "1", "conversation_id": conv_id},
        headers=headers,
    )
    assert "valid name" in bad_name.json()["answer"].lower()

    r2 = client.post(
        "/api/chat",
        json={"question": "Priya Nair", "conversation_id": conv_id},
        headers=headers,
    )
    assert "mobile number" in r2.json()["answer"].lower()

    bad_phone = client.post(
        "/api/chat",
        json={"question": "9876+543210", "conversation_id": conv_id},
        headers=headers,
    )
    assert "valid mobile number" in bad_phone.json()["answer"].lower()

    r3 = client.post(
        "/api/chat",
        json={"question": "+919820098200", "conversation_id": conv_id},
        headers=headers,
    )
    assert "which tata vehicle" in r3.json()["answer"].lower()

    r4 = client.post(
        "/api/chat",
        json={"question": "Tata Harrier", "conversation_id": conv_id},
        headers=headers,
    )
    assert "registration number" in r4.json()["answer"].lower()

    r5 = client.post(
        "/api/chat",
        json={"question": "mh12ab1234", "conversation_id": conv_id},
        headers=headers,
    )
    assert "type of service" in r5.json()["answer"].lower()

    r6 = client.post(
        "/api/chat",
        json={"question": "Periodic Maintenance", "conversation_id": conv_id},
        headers=headers,
    )
    assert "yyyy-mm-dd" in r6.json()["answer"].lower()

    past = (date.today() - timedelta(days=1)).isoformat()
    bad_date = client.post(
        "/api/chat",
        json={"question": past, "conversation_id": conv_id},
        headers=headers,
    )
    assert "today or a future date" in bad_date.json()["answer"].lower()

    r7 = client.post(
        "/api/chat",
        json={"question": _future_date(4), "conversation_id": conv_id},
        headers=headers,
    )
    assert "please verify your service request details" in r7.json()["answer"].lower()
    assert "MH12AB1234" in r7.json()["answer"]

    r8 = client.post(
        "/api/chat",
        json={"question": "Yes", "conversation_id": conv_id},
        headers=headers,
    )
    data = r8.json()
    assert data["service_request_id"] is not None
    assert "successfully submitted" in data["answer"].lower()

    created = client.get(
        f"/api/service-requests/{data['service_request_id']}",
        headers=headers,
    ).json()
    assert created["registration_number"] == "MH12AB1234"
    assert created["status"] == "pending"


def test_chat_test_drive_workflow_and_cancellation(
    client: TestClient,
    monkeypatch,
) -> None:
    conv_id, headers = _create_conversation(
        client, "sess_chat_td_flow", monkeypatch
    )

    for question in [
        "Book a test drive",
        "Rohan Kulkarni",
        "9876543210",
        "Tata Curvv.ev",
        _future_date(2),
    ]:
        client.post(
            "/api/chat",
            json={"question": question, "conversation_id": conv_id},
            headers=headers,
        )

    summary = client.post(
        "/api/chat",
        json={
            "question": "Pune Baner Showroom",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert "verify your test-drive request" in summary.json()["answer"].lower()

    confirm = client.post(
        "/api/chat",
        json={"question": "yes", "conversation_id": conv_id},
        headers=headers,
    )
    td_id = confirm.json()["test_drive_request_id"]
    assert td_id is not None
    assert (
        client.get(
            f"/api/test-drive-requests/{td_id}",
            headers=headers,
        ).status_code
        == 200
    )

    client.post(
        "/api/chat",
        json={
            "question": "Book a test drive",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    cancel_resp = client.post(
        "/api/chat",
        json={"question": "cancel", "conversation_id": conv_id},
        headers=headers,
    )
    assert "cancelled" in cancel_resp.json()["answer"].lower()
    assert cancel_resp.json()["test_drive_request_id"] is None


def test_chat_complaint_workflow_and_outdated_session(
    client: TestClient,
    db_session,
    monkeypatch,
) -> None:
    from app.models.conversation import Conversation

    conv_id, headers = _create_conversation(
        client, "sess_chat_complaint_flow", monkeypatch
    )

    for question in [
        "Register a complaint",
        "Meera Iyer",
        "+919900112233",
    ]:
        client.post(
            "/api/chat",
            json={"question": question, "conversation_id": conv_id},
            headers=headers,
        )

    bad_subj = client.post(
        "/api/chat",
        json={"question": "9900112233", "conversation_id": conv_id},
        headers=headers,
    )
    assert "phone number cannot be used" in bad_subj.json()["answer"].lower()

    client.post(
        "/api/chat",
        json={
            "question": "Delayed service delivery",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    summary = client.post(
        "/api/chat",
        json={
            "question": "Pickup promised at 5 PM is still pending.",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert "verify your complaint details" in summary.json()["answer"].lower()

    confirm = client.post(
        "/api/chat",
        json={"question": "confirm", "conversation_id": conv_id},
        headers=headers,
    )
    cid = confirm.json()["complaint_id"]
    assert cid is not None
    assert (
        client.get(
            f"/api/complaints/{cid}",
            headers=headers,
        ).json()["status"]
        == "open"
    )

    conv_obj = db_session.get(Conversation, conv_id)
    conv_obj.service_request_data = {
        "active": True,
        "booking_type": "complaint",
        "workflow_version": 1,
        "pending_field": "customer_name",
    }
    db_session.commit()

    outdated_resp = client.post(
        "/api/chat",
        json={"question": "Meera", "conversation_id": conv_id},
        headers=headers,
    )
    assert "outdated" in outdated_resp.json()["answer"].lower()

    cancel_resp = client.post(
        "/api/chat",
        json={
            "question": "cancel complaint",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert "cancelled" in cancel_resp.json()["answer"].lower()
