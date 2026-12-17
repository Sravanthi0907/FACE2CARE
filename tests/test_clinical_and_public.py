"""
Unit tests for emergency override, doctor scan rate limiting, payload validation, and public QR card (Req 9, 16, 17, 18).
"""
import base64
import pytest
from app.db import connection as db_conn, audit, entries as entry_repo
from app.security import ratelimit


def test_emergency_override_requires_reason_and_logs_override(doctor_client, create_user):
    """Req 9: Emergency override requires reason, sets read-only mode, and logs emergency_override."""
    pid = create_user(username="pat_unconscious", role="patient")

    # Attempt without reason -> fails validation
    no_reason_resp = doctor_client.post("/api/v1/clinical/open-record", json={
        "patient_id": pid,
        "verification_type": "unverified",
        "reason": ""
    })
    assert no_reason_resp.status_code == 200 or no_reason_resp.status_code == 400
    assert no_reason_resp.get_json()["ok"] is False

    # Open with emergency override
    resp = doctor_client.post("/api/v1/clinical/open-record", json={
        "patient_id": pid,
        "verification_type": "unverified",
        "reason": "Trauma patient unconscious with head injury, identity could not be verified"
    })
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["is_read_only"] is True
    assert data["identity_unconfirmed_banner"] is True

    # Verify audit log recorded emergency_override
    logs = audit.get_recent(limit=10)
    override_logs = [l for l in logs if l["action"] == "emergency_override" and l["patient_id"] == pid]
    assert len(override_logs) >= 1
    assert "Trauma patient" in override_logs[0]["reason"]


def test_emergency_override_strictly_blocks_editing(doctor_client, create_user):
    """Req 9: Attempting to add clinical entries in unverified/emergency mode is rejected with 403."""
    pid = create_user(username="pat_unverified_edit", role="patient")

    # Open record as unverified
    doctor_client.post("/api/v1/clinical/open-record", json={
        "patient_id": pid,
        "verification_type": "unverified",
        "reason": "Emergency scan unconfirmed"
    })

    # Attempt to post a clinical entry
    resp = doctor_client.post(f"/api/v1/clinical/patient/{pid}/entry", json={
        "entry_type": "diagnosis",
        "content": {"title": "Fractured femur", "notes": "Suspected fracture"}
    })
    assert resp.status_code == 403
    json_data = resp.get_json()
    assert json_data["ok"] is False
    assert "IDENTITY NOT CONFIRMED" in json_data["error"]["message"]


def test_doctor_hourly_scan_limit_blocks_31st_scan_and_logs_alert(app, create_user):
    """Req 16: Doctor hourly scan limit (30/hour) blocks the 31st scan and logs an alert."""
    with app.app_context():
        doc_id = create_user(username="doc_rate_limit", role="doctor")
        # Clear any prior scans
        with ratelimit._lock:
            ratelimit._doctor_scans[doc_id] = []

        # 30 allowed scans
        for i in range(30):
            allowed = ratelimit.check_doctor_scan_limit(doc_id, ip="127.0.0.1")
            assert allowed is True, f"Scan {i+1} should be allowed"

        # 31st scan must be BLOCKED
        blocked = ratelimit.check_doctor_scan_limit(doc_id, ip="127.0.0.1")
        assert blocked is False

        # Verify alert logged in audit_log
        logs = audit.get_recent(limit=5)
        alert_logs = [l for l in logs if l["action"] == "SCAN_LIMIT_EXCEEDED" and l["actor_id"] == doc_id]
        assert len(alert_logs) >= 1
        assert "Doctor exceeded 30 scans/hour" in alert_logs[0]["reason"]


def test_oversized_upload_rejected_with_clear_message(doctor_client):
    """Req 17: Oversized image (>2MB) is rejected with clear error message."""
    # Generate 2.5 MB fake base64 payload
    large_payload = base64.b64encode(b"A" * (2500000)).decode()
    resp = doctor_client.post("/api/v1/face/scan", json={
        "image": f"data:image/jpeg;base64,{large_payload}"
    })
    assert resp.status_code in (400, 413)
    if resp.is_json:
        json_data = resp.get_json()
        assert json_data["ok"] is False
    else:
        assert b"Too Large" in resp.data or b"exceeds" in resp.data or resp.status_code == 413


def test_non_image_upload_rejected_with_clear_message(doctor_client):
    """Req 17: Non-image or corrupted payload is rejected with friendly error."""
    invalid_payload = base64.b64encode(b"not an image file").decode()
    resp = doctor_client.post("/api/v1/face/scan", json={
        "image": f"data:image/jpeg;base64,{invalid_payload}"
    })
    assert resp.status_code in (400, 422)
    json_data = resp.get_json()
    assert json_data["ok"] is False
    assert "Could not decode" in json_data["error"]["message"] or "Invalid image" in json_data["error"]["message"]


def test_public_qr_card_returns_exactly_four_fields_and_404_on_disabled(client, app, create_user):
    """Req 18: Public QR card returns EXACTLY 4 allowed fields; 404s on invalid or revoked."""
    with app.app_context():
        pid = create_user(username="pat_qr_test", role="patient")
        # Generate token
        token = entry_repo.generate_public_card_token(pid)
        assert token is not None

    # 1. Fetch valid public card
    resp = client.get(f"/api/v1/public/card/{token}")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    card_data = data["data"]
    
    # Must have EXACTLY the 4 allowed fields
    expected_fields = {"name", "blood_group", "allergies", "emergency_contact"}
    assert set(card_data.keys()) == expected_fields
    assert card_data["blood_group"] == "O+"

    # 2. Disable public card
    with app.app_context():
        entry_repo.set_public_card_enabled(pid, enabled=False)

    # 3. Disabled card must return 404
    disabled_resp = client.get(f"/api/v1/public/card/{token}")
    assert disabled_resp.status_code == 404
    assert disabled_resp.get_json()["ok"] is False

    # 4. Non-existent token must return 404
    missing_resp = client.get("/api/v1/public/card/invalid_token_1234567890")
    assert missing_resp.status_code == 404
