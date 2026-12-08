
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_customer_session_token,
    hash_password,
    hash_token,
)
from app.models.admin_session import AdminSession
from app.models.admin_user import AdminUser


TEST_OTP_SECRET = "test-suite-otp-secret-key-at-least-32-characters"


def _future_date(days: int = 3) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _create_customer(
    client: TestClient,
    monkeypatch,
    name: str,
    phone: str,
    email: str | None = None,
) -> dict:
    """Create or authenticate a test customer through OTP."""

    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "otp_mock_sms_enabled", True)
    monkeypatch.setattr(settings, "auth_secret_key", TEST_OTP_SECRET)

    customer_data = {"name": name, "phone": phone}

    if email is not None:
        customer_data["email"] = email

    otp_response = client.post(
        "/api/auth/customer/request-otp",
        json=customer_data,
    )
    assert otp_response.status_code == 200, otp_response.text

    otp_data = otp_response.json()

    verify_response = client.post(
        "/api/auth/customer/verify-otp",
        json={
            **customer_data,
            "challenge_id": otp_data["challenge_id"],
            "otp": otp_data["development_otp"],
        },
    )
    assert verify_response.status_code == 200, verify_response.text

    return verify_response.json()


def _create_admin(
    db_session: Session,
    username: str = "staff_admin",
    password: str = "StrongPass!2026",
    is_active: bool = True,
) -> AdminUser:
    admin = AdminUser(
        username=username,
        password_hash=hash_password(password),
        full_name="Tata Support Admin",
        is_active=is_active,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


# =====================================================================
# CUSTOMER OTP AUTHENTICATION & OWNERSHIP TESTS
# =====================================================================


def test_customer_session_creation_validation_and_me(
    client: TestClient,
    monkeypatch,
) -> None:
    data = _create_customer(
        client,
        monkeypatch,
        name="Aarav Sharma",
        phone="+91 98765-43210",
        email="Aarav@Example.com",
    )

    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0
    assert data["customer"]["email"] == "aarav@example.com"
    assert data["customer"]["phone"] == "+919876543210"

    token = data["access_token"]

    me_resp = client.get(
        "/api/auth/customer/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == data["customer"]["id"]

    # Matching email and phone reuse the existing customer profile.
    reuse_data = _create_customer(
        client,
        monkeypatch,
        name="Aarav Sharma",
        phone="+919876543210",
        email="aarav@example.com",
    )
    assert reuse_data["customer"]["id"] == data["customer"]["id"]

    # A different phone must not take over an existing email.
    mismatch_data = {
        "name": "Impostor",
        "phone": "9999999999",
        "email": "aarav@example.com",
    }

    mismatch_request = client.post(
        "/api/auth/customer/request-otp",
        json=mismatch_data,
    )
    assert mismatch_request.status_code == 200, mismatch_request.text

    mismatch_otp_data = mismatch_request.json()

    mismatch_verify = client.post(
        "/api/auth/customer/verify-otp",
        json={
            **mismatch_data,
            "challenge_id": mismatch_otp_data["challenge_id"],
            "otp": mismatch_otp_data["development_otp"],
        },
    )
    assert mismatch_verify.status_code == 401, mismatch_verify.text


def test_customer_invalid_and_expired_tokens_rejected(
    client: TestClient,
    monkeypatch,
) -> None:
    assert client.get("/api/auth/customer/me").status_code == 401

    assert client.get(
        "/api/auth/customer/me",
        headers={"Authorization": "Bearer not-a-valid-token"},
    ).status_code == 401

    assert client.get(
        "/api/auth/customer/me",
        headers={"Authorization": "Bearer aaa.bbb.ccc"},
    ).status_code == 401

    cust = _create_customer(
        client,
        monkeypatch,
        name="Priya",
        phone="9876500001",
    )["customer"]

    expired_token, _ = create_customer_session_token(
        cust["id"],
        ttl_seconds=-10,
    )

    expired_resp = client.get(
        "/api/auth/customer/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_resp.status_code == 401
    assert "expired" in expired_resp.json()["detail"].lower()

    # A tampered signature must be rejected.
    valid_token, _ = create_customer_session_token(
        cust["id"],
        ttl_seconds=600,
    )
    parts = valid_token.split(".")
    tampered = f"{parts[0]}.{parts[1]}.{'A' * len(parts[2])}"

    assert client.get(
        "/api/auth/customer/me",
        headers={"Authorization": f"Bearer {tampered}"},
    ).status_code == 401


def test_customer_conversation_message_and_chat_isolation(
    client: TestClient,
    monkeypatch,
) -> None:
    s1 = _create_customer(
        client, monkeypatch, "Customer A", "9111111111", "a.cust@example.com"
    )
    s2 = _create_customer(
        client, monkeypatch, "Customer B", "9222222222", "b.cust@example.com"
    )

    headers_a = {"Authorization": f"Bearer {s1['access_token']}"}
    headers_b = {"Authorization": f"Bearer {s2['access_token']}"}

    # Customer A cannot spoof Customer B's customer_id.
    spoof_conv = client.post(
        "/api/conversations",
        json={
            "customer_id": s2["customer"]["id"],
            "session_id": "sess_spoof_cust",
        },
        headers=headers_a,
    )
    assert spoof_conv.status_code == 403

    # Customer A creates their own conversation.
    conv_a = client.post(
        "/api/conversations",
        json={"session_id": "sess_cust_a_001", "title": "Harrier Query"},
        headers=headers_a,
    )
    assert conv_a.status_code == 201
    assert conv_a.json()["customer_id"] == s1["customer"]["id"]
    conv_a_id = conv_a.json()["id"]

    my_convs_a = client.get("/api/conversations/my", headers=headers_a)
    assert my_convs_a.status_code == 200
    assert [c["id"] for c in my_convs_a.json()] == [conv_a_id]

    my_convs_b = client.get("/api/conversations/my", headers=headers_b)
    assert my_convs_b.status_code == 200
    assert my_convs_b.json() == []

    msg_a = client.post(
        "/api/messages",
        json={
            "conversation_id": conv_a_id,
            "sender": "customer",
            "message": "Hello",
        },
        headers=headers_a,
    )
    assert msg_a.status_code == 201
    msg_a_id = msg_a.json()["id"]

    assert client.get(
        f"/api/conversations/{conv_a_id}",
        headers=headers_a,
    ).status_code == 200

    assert client.get(
        f"/api/conversations/{conv_a_id}/messages",
        headers=headers_a,
    ).status_code == 200

    assert client.get(
        f"/api/messages/{msg_a_id}",
        headers=headers_a,
    ).status_code == 200

    # Customer B cannot access Customer A's conversation or messages.
    assert client.get(
        f"/api/conversations/{conv_a_id}",
        headers=headers_b,
    ).status_code == 403

    assert client.get(
        f"/api/conversations/{conv_a_id}/messages",
        headers=headers_b,
    ).status_code == 403

    assert client.get(
        f"/api/messages/{msg_a_id}",
        headers=headers_b,
    ).status_code == 403

    assert client.post(
        "/api/messages",
        json={
            "conversation_id": conv_a_id,
            "sender": "customer",
            "message": "Hijack",
        },
        headers=headers_b,
    ).status_code == 403

    assert client.post(
        "/api/chat",
        json={
            "question": "Inject into A's chat",
            "conversation_id": conv_a_id,
        },
        headers=headers_b,
    ).status_code == 403

    # Unauthenticated users cannot access or submit messages/chat.
    assert client.get(
        f"/api/conversations/{conv_a_id}"
    ).status_code == 401

    assert client.post(
        "/api/messages",
        json={
            "conversation_id": conv_a_id,
            "sender": "customer",
            "message": "Anon",
        },
    ).status_code == 401

    assert client.post(
        "/api/chat",
        json={
            "question": "Anon chat",
            "conversation_id": conv_a_id,
        },
    ).status_code == 401


def test_customer_booking_ownership_enforcement(
    client: TestClient,
    monkeypatch,
) -> None:
    s1 = _create_customer(
        client, monkeypatch, "Owner A", "9333333333"
    )
    s2 = _create_customer(
        client, monkeypatch, "Other B", "9444444444"
    )

    headers_a = {"Authorization": f"Bearer {s1['access_token']}"}
    headers_b = {"Authorization": f"Bearer {s2['access_token']}"}

    # Customer A cannot forge Customer B's ID.
    assert client.post(
        "/api/service-requests",
        json={
            "customer_id": s2["customer"]["id"],
            "customer_name": "Owner A",
            "phone": "9333333333",
            "vehicle_model": "Tata Harrier",
            "registration_number": "MH12AA1111",
            "service_type": "Repair",
            "preferred_date": _future_date(),
        },
        headers=headers_a,
    ).status_code == 403

    assert client.post(
        "/api/test-drive-requests",
        json={
            "customer_id": s2["customer"]["id"],
            "customer_name": "Owner A",
            "phone": "9333333333",
            "vehicle_model": "Tata Curvv.ev",
            "preferred_date": _future_date(),
            "preferred_location": "Pune",
        },
        headers=headers_a,
    ).status_code == 403

    assert client.post(
        "/api/complaints",
        json={
            "customer_id": s2["customer"]["id"],
            "customer_name": "Owner A",
            "phone": "9333333333",
            "subject": "Spoofed complaint",
            "description": "Attempting to attach complaint to another customer.",
        },
        headers=headers_a,
    ).status_code == 403

    # Customer A creates their own records without supplying customer_id.
    sr_resp = client.post(
        "/api/service-requests",
        json={
            "customer_name": "Owner A",
            "phone": "9333333333",
            "vehicle_model": "Tata Harrier",
            "registration_number": "MH12AA1111",
            "service_type": "Periodic Maintenance",
            "preferred_date": _future_date(),
        },
        headers=headers_a,
    )
    assert sr_resp.status_code == 201, sr_resp.text
    sr = sr_resp.json()

    td_resp = client.post(
        "/api/test-drive-requests",
        json={
            "customer_name": "Owner A",
            "phone": "9333333333",
            "vehicle_model": "Tata Safari",
            "preferred_date": _future_date(),
            "preferred_location": "Mumbai",
        },
        headers=headers_a,
    )
    assert td_resp.status_code == 201, td_resp.text
    td = td_resp.json()

    comp_resp = client.post(
        "/api/complaints",
        json={
            "customer_name": "Owner A",
            "phone": "9333333333",
            "subject": "AC vent noise",
            "description": "Rattling sound from dashboard AC vent.",
        },
        headers=headers_a,
    )
    assert comp_resp.status_code == 201, comp_resp.text
    comp = comp_resp.json()

    assert sr["customer_id"] == s1["customer"]["id"]
    assert td["customer_id"] == s1["customer"]["id"]
    assert comp["customer_id"] == s1["customer"]["id"]

    # Owner A can access their own records.
    assert client.get(
        f"/api/service-requests/{sr['id']}",
        headers=headers_a,
    ).status_code == 200

    assert client.get(
        f"/api/test-drive-requests/{td['id']}",
        headers=headers_a,
    ).status_code == 200

    assert client.get(
        f"/api/complaints/{comp['id']}",
        headers=headers_a,
    ).status_code == 200

    bookings_a = client.get(
        "/api/auth/customer/bookings",
        headers=headers_a,
    ).json()

    assert len(bookings_a["service_requests"]) == 1
    assert len(bookings_a["test_drive_requests"]) == 1
    assert len(bookings_a["complaints"]) == 1

    # Customer B is blocked and sees an empty bookings list.
    assert client.get(
        f"/api/service-requests/{sr['id']}",
        headers=headers_b,
    ).status_code == 403

    assert client.get(
        f"/api/test-drive-requests/{td['id']}",
        headers=headers_b,
    ).status_code == 403

    assert client.get(
        f"/api/complaints/{comp['id']}",
        headers=headers_b,
    ).status_code == 403

    assert client.get(
        "/api/auth/customer/bookings",
        headers=headers_b,
    ).json() == {
        "service_requests": [],
        "test_drive_requests": [],
        "complaints": [],
    }


# =====================================================================
# ADMIN LOGIN, COOKIE SESSION, CSRF, LOGOUT & EXPIRATION TESTS
# =====================================================================


def test_admin_login_cookie_attributes_csrf_and_logout(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(
        db_session,
        username="mgr_tata",
        password="SecretAdmin!99",
    )

    # Password is stored hashed, never plaintext.
    assert admin.password_hash != "SecretAdmin!99"
    assert admin.password_hash.startswith("$2")

    # Protected endpoints fail with 401 when unauthenticated.
    for protected_url in [
        "/api/auth/admin/me",
        "/api/customers",
        "/api/conversations",
        "/api/service-requests",
        "/api/test-drive-requests",
        "/api/complaints",
    ]:
        assert client.get(protected_url).status_code == 401

    # Invalid credentials are rejected.
    bad_pw = client.post(
        "/api/auth/admin/login",
        json={"username": "mgr_tata", "password": "wrong-password"},
    )
    assert bad_pw.status_code == 401

    bad_user = client.post(
        "/api/auth/admin/login",
        json={
            "username": "nonexistent",
            "password": "SecretAdmin!99",
        },
    )
    assert bad_user.status_code == 401

    # Valid login sets HttpOnly session cookie and CSRF cookie.
    login_resp = client.post(
        "/api/auth/admin/login",
        json={
            "username": "mgr_tata",
            "password": "SecretAdmin!99",
        },
    )
    assert login_resp.status_code == 200

    body = login_resp.json()
    assert body["admin"]["username"] == "mgr_tata"
    assert body["csrf_token"]
    assert "password" not in login_resp.text.lower()

    set_cookie_headers = login_resp.headers.get_list("set-cookie")
    session_cookie_hdr = next(
        h for h in set_cookie_headers
        if h.startswith(f"{settings.admin_cookie_name}=")
    )
    assert "httponly" in session_cookie_hdr.lower()
    assert "samesite=lax" in session_cookie_hdr.lower()

    csrf_token = body["csrf_token"]

    # Cookie-authenticated GET works.
    me_resp = client.get("/api/auth/admin/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["auth_mode"] == "cookie"
    assert me_resp.json()["admin"]["username"] == "mgr_tata"

    # State-changing cookie requests require a CSRF header.
    no_csrf = client.post(
        "/api/complaints",
        json={
            "customer_name": "Meera",
            "phone": "9876543210",
            "subject": "Paint defect",
            "description": "Minor scratch spotted on rear bumper.",
        },
    )
    assert no_csrf.status_code == 403
    assert "csrf" in no_csrf.json()["detail"].lower()

    wrong_csrf = client.post(
        "/api/complaints",
        json={
            "customer_name": "Meera",
            "phone": "9876543210",
            "subject": "Paint defect",
            "description": "Minor scratch spotted on rear bumper.",
        },
        headers={"X-CSRF-Token": "tampered-csrf"},
    )
    assert wrong_csrf.status_code == 403

    created_comp = client.post(
        "/api/complaints",
        json={
            "customer_name": "Meera",
            "phone": "9876543210",
            "subject": "Paint defect",
            "description": "Minor scratch spotted on rear bumper.",
        },
        headers={"X-CSRF-Token": csrf_token},
    )
    assert created_comp.status_code == 201
    comp_id = created_comp.json()["id"]

    # PATCH status without CSRF -> 403; with valid CSRF -> 200.
    assert client.patch(
        f"/api/complaints/{comp_id}/status",
        json={"status": "resolved"},
    ).status_code == 403

    patch_ok = client.patch(
        f"/api/complaints/{comp_id}/status",
        json={"status": "resolved"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert patch_ok.status_code == 200
    assert patch_ok.json()["status"] == "resolved"

    # Logout requires CSRF and revokes the session.
    saved_cookie = client.cookies.get(settings.admin_cookie_name)
    assert client.post("/api/auth/admin/logout").status_code == 403

    logout_ok = client.post(
        "/api/auth/admin/logout",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert logout_ok.status_code == 200

    assert client.get("/api/complaints").status_code == 401

    # Replaying the old cookie must fail because its DB session is revoked.
    client.cookies.set(settings.admin_cookie_name, saved_cookie)
    assert client.get("/api/complaints").status_code == 401


def test_expired_admin_session_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(
        db_session,
        username="exp_admin",
        password="SecretAdmin!99",
    )

    raw_token = "expired-admin-session-token-value"
    expired_session = AdminSession(
        admin_user_id=admin.id,
        token_hash=hash_token(raw_token),
        csrf_token_hash=hash_token("csrf-val"),
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    db_session.add(expired_session)
    db_session.commit()

    client.cookies.set(settings.admin_cookie_name, raw_token)
    resp = client.get("/api/complaints")
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()
