"""
Unit tests for authentication, PIN fallback, lockout, and password boundaries (Req 1, 6, 7).
"""
import pytest
from app.db import connection as db_conn, users as user_repo, audit


def test_admin_password_login_success(client, create_user):
    """Req 1: Password login succeeds for Admin with correct credentials."""
    username = "super_admin"
    password = "SuperPassword10!"
    create_user(username=username, role="admin", password=password)

    resp = client.post("/api/v1/auth/signin/admin", json={
        "username": username,
        "password": password
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["data"]["role"] == "admin"


def test_admin_password_login_invalid(client, create_user):
    """Req 1: Admin password login rejected with wrong password."""
    username = "super_admin_2"
    password = "CorrectPassword10!"
    create_user(username=username, role="admin", password=password)

    resp = client.post("/api/v1/auth/signin/admin", json={
        "username": username,
        "password": "WrongPassword!"
    })
    assert resp.status_code == 401
    assert resp.get_json()["ok"] is False


def test_patient_and_doctor_password_login_rejected(client, create_user):
    """Req 1: Patients and Doctors cannot sign in with passwords via admin endpoint."""
    create_user(username="pat_user", role="patient", pin="123456")
    create_user(username="doc_user", role="doctor", pin="123456")

    # Patient attempt on admin password endpoint
    p_resp = client.post("/api/v1/auth/signin/admin", json={
        "username": "pat_user",
        "password": "AnyPassword123"
    })
    assert p_resp.status_code == 401
    assert p_resp.get_json()["ok"] is False

    # Doctor attempt on admin password endpoint
    d_resp = client.post("/api/v1/auth/signin/admin", json={
        "username": "doc_user",
        "password": "AnyPassword123"
    })
    assert d_resp.status_code == 401
    assert d_resp.get_json()["ok"] is False


def test_account_lockout_after_five_failed_attempts(app, client, create_user):
    """Req 6: 5 failed attempts within 5 minutes locks the account for 15 minutes."""
    username = "target_lockout_user"
    create_user(username=username, role="patient", pin="555555")

    with app.app_context():
        user = user_repo.get_by_username(username)
        uid = user["id"]

    # Send 5 incorrect PIN attempts
    for i in range(5):
        resp = client.post("/api/v1/auth/signin/pin", json={
            "user_id": uid,
            "pin": "000000"
        })
        assert resp.status_code in (400, 401, 403)
        assert resp.get_json()["ok"] is False

    # 6th attempt should be blocked by account lockout (code LOCKED / 403)
    resp6 = client.post("/api/v1/auth/signin/pin", json={
        "user_id": uid,
        "pin": "555555"  # even correct pin must be blocked
    })
    assert resp6.status_code == 403
    json_data = resp6.get_json()
    assert json_data["error"]["code"] == "LOCKED"
    assert "Too many tries" in json_data["error"]["message"]


def test_pin_login_success_and_audit_log(app, client, create_user):
    """Req 7: Fallback PIN login works and is explicitly logged in audit_log as PIN_LOGIN_SUCCESS."""
    username = "pin_test_user"
    pin = "654321"
    uid = create_user(username=username, role="patient", pin=pin)

    resp = client.post("/api/v1/auth/signin/pin", json={
        "user_id": uid,
        "pin": pin
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["data"]["active_role"] == "patient"

    # Verify audit log contains PIN_LOGIN_SUCCESS
    with app.app_context():
        logs = audit.get_recent(limit=10)
        pin_logs = [l for l in logs if l["action"] == "PIN_LOGIN_SUCCESS" and l["actor_id"] == uid]
        assert len(pin_logs) >= 1
        assert "PIN sign-in" in pin_logs[0]["reason"]


def test_signin_with_phone_number_success(client, create_user):
    """Verify users can sign in using phone number instead of username."""
    phone = "9123456780"
    username = "phone_signin_user"
    pin = "123456"
    uid = create_user(username=username, role="patient", phone=phone, pin=pin)

    # Check username endpoint using phone number
    chk_resp = client.post("/api/v1/auth/signin/check-username", json={
        "username": phone,
        "portal": "patient"
    })
    assert chk_resp.status_code == 200
    chk_data = chk_resp.get_json()
    assert chk_data["ok"] is True
    assert chk_data["data"]["user_id"] == uid
    assert chk_data["data"]["username"] == username
