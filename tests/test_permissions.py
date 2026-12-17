"""
Unit tests for role isolation and permission boundaries (Req 2, 3, 4, 5).
"""
import pytest
from app.db import patients as pat_repo, audit, faces as face_repo
from app.security.crypto import encrypt_embeddings


def test_admin_cannot_access_patient_medical_details(admin_client, create_user):
    """Req 2: Admin cannot open patient records or query clinical endpoints."""
    pid = create_user(username="pat_bob", role="patient")
    
    # Attempt to open patient record via clinical API
    resp = admin_client.post("/api/v1/clinical/open-record", json={
        "patient_id": pid,
        "reason": "Administrative inquiry",
        "verification_type": "verified"
    })
    # Should be rejected with 403 (FORBIDDEN)
    assert resp.status_code == 403
    assert resp.get_json()["ok"] is False


def test_admin_cannot_access_patient_thumbnail(app, admin_client, create_user):
    """Req 2: Admin cannot view patient face thumbnails (authenticated /thumbs/ route blocks admin with 403)."""
    pid = create_user(username="pat_carol", role="patient")
    thumb_file = f"u{pid}_thumb.jpg"
    
    with app.app_context():
        face_repo.upsert_template(
            user_id=pid,
            embeddings_enc=encrypt_embeddings([[0.0] * 128]),
            augmented_enc=encrypt_embeddings([]),
            centroid_enc=encrypt_embeddings([0.0] * 128),
            thumb_file=thumb_file,
            consent_active=1
        )
    
    # Try accessing a patient thumbnail
    resp = admin_client.get(f"/thumbs/{thumb_file}")
    assert resp.status_code == 403


def test_unapproved_doctor_cannot_open_patient_record(unapproved_doctor_client, create_user):
    """Req 3: Unapproved / pending doctor receives 403 on clinical routes."""
    pid = create_user(username="pat_david", role="patient")

    resp = unapproved_doctor_client.post("/api/v1/clinical/open-record", json={
        "patient_id": pid,
        "reason": "Emergency trauma evaluation",
        "verification_type": "verified"
    })
    assert resp.status_code == 403
    data = resp.get_json()
    assert data["ok"] is False
    assert "pending approval" in data["error"]["message"]


def test_approved_doctor_can_open_patient_record_and_logs_access(app, doctor_client, create_user):
    """Req 4: Approved Doctor can open patient records, and the access is logged."""
    pid = create_user(username="pat_eva", role="patient")

    resp = doctor_client.post("/api/v1/clinical/open-record", json={
        "patient_id": pid,
        "reason": "Patient presented with acute trauma in ER",
        "verification_type": "verified"
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert "patient" in data["data"]
    assert data["data"]["patient"]["blood_group"] == "O+"

    # Verify audit log recorded this clinical access with reason
    with app.app_context():
        logs = audit.get_recent(limit=10)
        access_logs = [l for l in logs if l["action"] in ("record_view", "OPEN_RECORD") and l["patient_id"] == pid]
        assert len(access_logs) >= 1
        assert access_logs[0]["reason"] == "Patient presented with acute trauma in ER"


def test_patient_can_view_own_record_and_edit_allowed_fields(patient_client):
    """Req 5: Patient can view own record and update personal fields."""
    # View own record
    resp = patient_client.get("/api/v1/patient/record")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["data"]["blood_group"] == "O+"

    # Update allowed personal fields (emergency contact, phone)
    update_resp = patient_client.put("/api/v1/patient/profile", json={
        "phone": "9998887776",
        "emergency_contacts": [{"name": "New Next of Kin", "phone": "9991112223"}]
    })
    assert update_resp.status_code == 200
    assert update_resp.get_json()["ok"] is True


def test_patient_cannot_edit_clinical_fields(patient_client):
    """Req 5: Patient cannot edit clinical fields (blood group, allergies, conditions)."""
    # Attempting to supply clinical fields to profile update must be ignored/rejected
    resp = patient_client.put("/api/v1/patient/profile", json={
        "blood_group": "AB-",
        "allergies": ["No known allergies"],
        "conditions": ["None"]
    })
    assert resp.status_code == 200
    # Check that patient record's blood group remains unchanged (O+)
    rec_resp = patient_client.get("/api/v1/patient/record")
    assert rec_resp.get_json()["data"]["blood_group"] == "O+"


def test_patient_profile_and_record_payload_structure(patient_client):
    """Verify that patient profile and record APIs return both flat and nested keys."""
    prof_resp = patient_client.get("/api/v1/patient/profile")
    assert prof_resp.status_code == 200
    pdata = prof_resp.get_json()["data"]
    # Flat keys
    assert "full_name" in pdata
    assert "blood_group" in pdata
    assert "allergies" in pdata
    assert "conditions" in pdata
    assert "emergency_contacts" in pdata
    # Nested keys for resilient frontend consumption
    assert "user" in pdata and pdata["user"]["full_name"] == pdata["full_name"]
    assert "profile" in pdata and pdata["profile"]["blood_group"] == pdata["blood_group"]

    rec_resp = patient_client.get("/api/v1/patient/record")
    assert rec_resp.status_code == 200
    rdata = rec_resp.get_json()["data"]
    assert "blood_group" in rdata
    assert "profile" in rdata and rdata["profile"]["blood_group"] == rdata["blood_group"]
