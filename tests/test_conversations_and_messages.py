from fastapi.testclient import TestClient


def test_create_conversation_and_save_messages(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    cust_resp = client.post(
        "/api/customers",
        json={"name": "Vikram Rao", "email": "vikram@example.com", "phone": "9812345678"},
        headers=admin_headers,
    )
    customer_id = cust_resp.json()["id"]

    conv_resp = client.post(
        "/api/conversations",
        json={
            "customer_id": customer_id,
            "session_id": "sess_punch_ev_001",
            "title": "Tata Punch.ev Range Inquiry",
        },
        headers=admin_headers,
    )
    assert conv_resp.status_code == 201
    conv = conv_resp.json()
    assert conv["customer_id"] == customer_id
    assert conv["session_id"] == "sess_punch_ev_001"

    msg1 = client.post(
        "/api/messages",
        json={
            "conversation_id": conv["id"],
            "sender": "customer",
            "message": "What battery options does Punch.ev offer?",
        },
        headers=admin_headers,
    )
    assert msg1.status_code == 201
    msg1_data = msg1.json()
    assert msg1_data["sender"] == "customer"

    msg2 = client.post(
        "/api/messages",
        json={
            "conversation_id": conv["id"],
            "sender": "assistant",
            "message": "Tata Punch.ev offers Medium Range and Long Range battery packs.",
            "agent_name": "SalesAssistant",
        },
        headers=admin_headers,
    )
    assert msg2.status_code == 201
    assert msg2.json()["agent_name"] == "SalesAssistant"

    get_msg = client.get(f"/api/messages/{msg1_data['id']}", headers=admin_headers)
    assert get_msg.status_code == 200
    assert get_msg.json()["message"] == "What battery options does Punch.ev offer?"

    conv_msgs = client.get(
        f"/api/conversations/{conv['id']}/messages", headers=admin_headers
    )
    assert conv_msgs.status_code == 200
    messages = conv_msgs.json()
    assert len(messages) == 2
    assert [m["sender"] for m in messages] == ["customer", "assistant"]


def test_conversation_and_message_validation(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    conv = client.post(
        "/api/conversations",
        json={"session_id": "sess_unique_101"},
        headers=admin_headers,
    )
    assert conv.status_code == 201
    conv_id = conv.json()["id"]

    dup_session = client.post(
        "/api/conversations",
        json={"session_id": "sess_unique_101"},
        headers=admin_headers,
    )
    assert dup_session.status_code == 409

    invalid_sender = client.post(
        "/api/messages",
        json={
            "conversation_id": conv_id,
            "sender": "system",
            "message": "Not allowed sender",
        },
        headers=admin_headers,
    )
    assert invalid_sender.status_code == 422

    missing_conv = client.post(
        "/api/messages",
        json={
            "conversation_id": 99999,
            "sender": "customer",
            "message": "Hello?",
        },
        headers=admin_headers,
    )
    assert missing_conv.status_code == 404
