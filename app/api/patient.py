"""
Patient Portal API — Self-service profile, privacy controls, audit history, reminders, and QR health card.
Blueprint prefix: /api/v1/patient
"""
import json
import logging
from datetime import datetime, date
from flask import Blueprint, request, jsonify

from app.db import (
    users as user_repo,
    patients as pat_repo,
    entries as entry_repo,
    audit,
    faces as face_repo,
    connection as db_conn
)
from app.security.auth import get_current_user
from app.security.permissions import api_success, api_error, requires_role
from app.face.gallery import load_gallery

bp = Blueprint("api_patient", __name__, url_prefix="/api/v1/patient")
logger = logging.getLogger(__name__)


def _calculate_age(dob_str: str) -> str:
    if not dob_str:
        return "Unknown"
    try:
        dob = datetime.strptime(dob_str, "%Y-%m-%d").date()
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        return f"{age} yrs"
    except Exception:
        return "Unknown"


# ----------------------------------------------------------------------------
# Patient Profile
# ----------------------------------------------------------------------------

@bp.route("/profile", methods=["GET"])
@requires_role("patient")
def get_own_profile():
    """Retrieve own profile for patient view."""
    user = get_current_user()
    user_row = user_repo.get_by_id(user["id"])
    profile = pat_repo.get_profile(user["id"])
    if not profile:
        return api_error("NOT_FOUND", "Profile not found.", 404)

    allergies = json.loads(profile["allergies_json"] or "[]")
    conditions = json.loads(profile["conditions_json"] or "[]")
    implants = json.loads(profile["implants_json"] or "[]")
    contacts = json.loads(profile["emergency_contacts_json"] or "[]")

    thumb_file = face_repo.get_thumb_file(user["id"])
    template = face_repo.get_template(user["id"])

    payload = {
        "user_id": user["id"],
        "username": user_row["username"],
        "patient_code": profile["patient_code"],
        "full_name": user_row["full_name"],
        "dob": user_row["dob"],
        "age": _calculate_age(user_row["dob"]),
        "gender": user_row["gender"],
        "phone": user_row["phone"],
        "aadhaar_last4": user_row["aadhaar_last4"],  # Only last 4 shown
        "thumb_url": f"/thumbs/{thumb_file}" if thumb_file else None,
        "blood_group": profile["blood_group"],
        "allergies": allergies,
        "conditions": conditions,
        "implants": implants,
        "emergency_contacts": contacts,
        "insurance_no": profile["insurance_no"],
        "address": profile["address"],
        "language": profile["language"],
        "consent_active": bool(template["consent_active"]) if template else False,
        "enrolled_at": template["enrolled_at"] if template else None,
        "emergency_id_allowed": bool(profile["emergency_id_allowed"])
    }
    # Provide nested namespaces for backwards-compatibility with both payload formats
    payload["user"] = {
        "id": user["id"],
        "username": user_row["username"],
        "full_name": user_row["full_name"],
        "dob": user_row["dob"],
        "gender": user_row["gender"],
        "phone": user_row["phone"],
        "aadhaar_last4": user_row["aadhaar_last4"]
    }
    payload["profile"] = {
        "patient_code": profile["patient_code"],
        "blood_group": profile["blood_group"],
        "allergies": allergies,
        "conditions": conditions,
        "implants": implants,
        "emergency_contacts": contacts,
        "insurance_no": profile["insurance_no"],
        "address": profile["address"],
        "language": profile["language"]
    }
    return api_success(payload)


@bp.route("/profile", methods=["PUT"])
@requires_role("patient")
def update_own_profile():
    """
    Patient self-edit: phone, address, insurance_no, language, emergency_contacts.
    Patients CANNOT edit clinical fields (blood group, allergies, conditions, notes).
    """
    user = get_current_user()
    data = request.get_json(silent=True) or {}

    pat_repo.update_patient_editable_fields(
        user_id=user["id"],
        phone=data.get("phone"),
        address=data.get("address"),
        insurance_no=data.get("insurance_no"),
        language=data.get("language"),
        emergency_contacts=data.get("emergency_contacts")
    )

    audit.log(
        action="PATIENT_PROFILE_EDIT",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason="Patient self-service profile update",
        method="system",
        ip=request.remote_addr
    )

    return api_success({"message": "Profile updated successfully."})


# ----------------------------------------------------------------------------
# Patient Medical Record (Read-Only)
# ----------------------------------------------------------------------------

@bp.route("/record", methods=["GET"])
@requires_role("patient")
def get_own_record():
    """
    Patient views own complete medical history.
    Includes 'who and when' on each entry. No edit controls.
    """
    user = get_current_user()
    user_row = user_repo.get_by_id(user["id"])
    profile = pat_repo.get_profile(user["id"])
    if not profile:
        return api_error("NOT_FOUND", "Profile not found.", 404)

    meds = entry_repo.get_medications(user["id"], active_only=False)
    entries = entry_repo.get_latest_entries(user["id"])

    parsed_entries = []
    for e in entries:
        ed = dict(e)
        try:
            cj = json.loads(ed.get("content_json") or "{}")
            if isinstance(cj, dict):
                ed["content"] = cj.get("note") or cj.get("text") or cj.get("content") or json.dumps(cj)
                ed["vitals"] = cj.get("vitals") or {}
            else:
                ed["content"] = str(cj)
                ed["vitals"] = {}
        except Exception:
            ed["content"] = ed.get("content_json")
            ed["vitals"] = {}
        parsed_entries.append(ed)

    audit.log(
        action="PATIENT_RECORD_VIEW",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason="Patient accessed own health record",
        method="system",
        ip=request.remote_addr
    )

    rec_payload = {
        "patient_code": profile["patient_code"],
        "full_name": user_row["full_name"],
        "blood_group": profile["blood_group"],
        "allergies": json.loads(profile["allergies_json"] or "[]"),
        "conditions": json.loads(profile["conditions_json"] or "[]"),
        "implants": json.loads(profile["implants_json"] or "[]"),
        "medications": [dict(m) for m in meds],
        "entries": parsed_entries
    }
    rec_payload["profile"] = {
        "patient_code": profile["patient_code"],
        "blood_group": profile["blood_group"],
        "allergies": rec_payload["allergies"],
        "conditions": rec_payload["conditions"],
        "implants": rec_payload["implants"]
    }
    return api_success(rec_payload)


# ----------------------------------------------------------------------------
# Access History (DPDP Act Compliance)
# ----------------------------------------------------------------------------

@bp.route("/access-history", methods=["GET"])
@requires_role("patient")
def get_access_history():
    """Returns list of all doctors and clinical accesses to this patient's record."""
    user = get_current_user()
    history = audit.get_patient_access_history(user["id"])
    return api_success({"access_history": [dict(h) for h in history]})


# ----------------------------------------------------------------------------
# Privacy & Data Sovereignty Controls
# ----------------------------------------------------------------------------

@bp.route("/consent", methods=["POST"])
@requires_role("patient")
def toggle_consent():
    """
    Toggle consent for emergency face identification.
    OFF immediately removes the patient from the matching gallery matrix.
    """
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    consent_active = bool(data.get("consent_active", True))

    face_repo.set_consent(user["id"], consent_active)
    pat_repo.set_emergency_id_allowed(user["id"], consent_active)

    # Immediately rebuild in-memory gallery
    load_gallery()

    audit.log(
        action="CONSENT_CHANGE",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason=f"Patient set emergency face identification to {'ON' if consent_active else 'OFF'}",
        method="system",
        details={"consent_active": consent_active},
        ip=request.remote_addr
    )

    return api_success({
        "consent_active": consent_active,
        "message": f"Emergency face identification is now {'active' if consent_active else 'disabled'}."
    })


@bp.route("/delete-face", methods=["POST"])
@requires_role("patient")
def delete_face_data():
    """
    Permanently delete stored face template and thumbnail file.
    User can still sign in with their 6-digit PIN.
    """
    user = get_current_user()
    thumb_file = face_repo.get_thumb_file(user["id"])
    if thumb_file:
        from app import config as cfg
        t_path = cfg.THUMBS_DIR / thumb_file
        if t_path.exists():
            t_path.unlink()

    face_repo.delete_template(user["id"])
    load_gallery()

    audit.log(
        action="FACE_DATA_DELETED",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason="Patient permanently erased face template and thumbnail",
        method="system",
        ip=request.remote_addr
    )

    return api_success({"message": "Biometric face template permanently deleted. You can sign in using your PIN."})


@bp.route("/export", methods=["GET"])
@requires_role("patient")
def export_my_data():
    """
    Right to Data Portability: export complete personal and medical data as JSON.
    Never includes raw biometric face embeddings!
    """
    user = get_current_user()
    user_row = user_repo.get_by_id(user["id"])
    profile = pat_repo.get_profile(user["id"])
    meds = entry_repo.get_medications(user["id"])
    entries = entry_repo.get_entries(user["id"])
    reminders = entry_repo.get_reminders(user["id"], active_only=False)

    data = {
        "export_timestamp": datetime.now().isoformat(),
        "account": {
            "username": user_row["username"],
            "full_name": user_row["full_name"],
            "dob": user_row["dob"],
            "gender": user_row["gender"],
            "phone": user_row["phone"],
            "aadhaar_last4": user_row["aadhaar_last4"],
            "created_at": user_row["created_at"]
        },
        "profile": {
            "patient_code": profile["patient_code"],
            "blood_group": profile["blood_group"],
            "allergies": json.loads(profile["allergies_json"] or "[]"),
            "conditions": json.loads(profile["conditions_json"] or "[]"),
            "implants": json.loads(profile["implants_json"] or "[]"),
            "emergency_contacts": json.loads(profile["emergency_contacts_json"] or "[]"),
            "insurance_no": profile["insurance_no"],
            "address": profile["address"],
            "language": profile["language"]
        },
        "prescriptions": [dict(m) for m in meds],
        "clinical_entries": [dict(e) for e in entries],
        "reminders": [dict(r) for r in reminders]
    }

    audit.log(
        action="DATA_EXPORT",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason="Patient downloaded complete JSON health record",
        method="system",
        ip=request.remote_addr
    )

    return api_success(data)


@bp.route("/delete-account", methods=["POST"])
@requires_role("patient")
def delete_account():
    """
    Right to Erasure: user types DELETE.
    Removes personal data, deletes face template and thumbnail,
    keeps anonymized audit rows.
    """
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    confirmation = (data.get("confirmation") or "").strip()

    if confirmation != "DELETE":
        return api_error("VALIDATION", "Type DELETE to confirm account deletion.")

    # 1. Erase face template and thumbnail
    thumb_file = face_repo.get_thumb_file(user["id"])
    if thumb_file:
        from app import config as cfg
        t_path = cfg.THUMBS_DIR / thumb_file
        if t_path.exists():
            t_path.unlink()
    face_repo.delete_template(user["id"])

    # 2. Anonymize user record
    with db_conn.transaction():
        db_conn.execute(
            """
            UPDATE users SET
                full_name = 'Deleted Account',
                phone = NULL,
                dob = NULL,
                aadhaar_hash = NULL,
                aadhaar_last4 = NULL,
                pin_hash = NULL,
                status = 'suspended'
            WHERE id = ?
            """,
            (user["id"],)
        )
        db_conn.execute(
            """
            UPDATE patient_profiles SET
                address = NULL,
                insurance_no = NULL,
                emergency_contacts_json = '[]',
                emergency_id_allowed = 0
            WHERE user_id = ?
            """,
            (user["id"],)
        )

    load_gallery()
    from app.security.auth import logout_user
    logout_user()

    return api_success({"message": "Account personal data successfully erased."})


# ----------------------------------------------------------------------------
# Reminders CRUD
# ----------------------------------------------------------------------------

@bp.route("/reminders", methods=["GET"])
@requires_role("patient")
def list_reminders():
    user = get_current_user()
    rems = entry_repo.get_reminders(user["id"], active_only=False)
    results = []
    for r in rems:
        results.append({
            "id": r["id"],
            "medicine": r["medicine"],
            "dose": r["dose"],
            "times": json.loads(r["times_json"] or "[]"),
            "days": json.loads(r["days_json"] or "[]"),
            "active": bool(r["active"])
        })
    return api_success({"reminders": results})


@bp.route("/reminders", methods=["POST"])
@requires_role("patient")
def create_reminder():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    med = (data.get("medicine") or data.get("drug_name") or "").strip()
    if not med:
        return api_error("VALIDATION", "Medicine name is required.")

    times = data.get("times")
    if not times and data.get("time_of_day"):
        times = [data.get("time_of_day")]
    days = data.get("days", [])

    rid = entry_repo.add_reminder(
        patient_id=user["id"],
        medicine=med,
        dose=data.get("dose") or data.get("dosage") or "",
        times=times or [],
        days=days or []
    )
    return api_success({"reminder_id": rid}, status=201)


@bp.route("/reminders/<int:rid>", methods=["PUT"])
@requires_role("patient")
def update_reminder(rid: int):
    data = request.get_json(silent=True) or {}
    entry_repo.update_reminder(
        reminder_id=rid,
        medicine=data.get("medicine"),
        dose=data.get("dose"),
        times=data.get("times"),
        days=data.get("days"),
        active=1 if data.get("active") else 0
    )
    return api_success({"message": "Reminder updated."})


@bp.route("/reminders/<int:rid>", methods=["DELETE"])
@requires_role("patient")
def delete_reminder(rid: int):
    user = get_current_user()
    entry_repo.delete_reminder(rid, user["id"])
    return api_success({"message": "Reminder deleted."})


# ----------------------------------------------------------------------------
# Correction Requests
# ----------------------------------------------------------------------------

@bp.route("/correction", methods=["POST"])
@requires_role("patient")
def submit_correction():
    """Patient reports an inaccuracy on a clinical field."""
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    field = data.get("field_name")
    req_text = (data.get("requested_text") or "").strip()

    if not field or not req_text:
        return api_error("VALIDATION", "Field name and requested correction text are required.")

    cid = entry_repo.create_correction_request(user["id"], field, req_text)

    audit.log(
        action="CORRECTION_REQUEST",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason=f"Patient requested correction on field '{field}'",
        method="system",
        details={"correction_id": cid, "field_name": field, "text": req_text},
        ip=request.remote_addr
    )

    return api_success({"correction_id": cid}, status=201)


# ----------------------------------------------------------------------------
# Public QR Health Card Management
# ----------------------------------------------------------------------------

@bp.route("/qr-card", methods=["GET"])
@requires_role("patient")
def get_qr_card():
    """
    Get QR emergency card configuration and render real SVG QR code.
    Uses 'segno' to render a real server-side SVG QR code pointing to /c/<token>.
    """
    user = get_current_user()
    card = entry_repo.get_public_card(user["id"])
    if not card:
        # Create disabled default card
        entry_repo.set_public_card_enabled(user["id"], enabled=False)
        card = entry_repo.get_public_card(user["id"])

    token = card["token"]
    enabled = bool(card["enabled"])

    # Generate real QR code as SVG string using segno
    import segno
    host_url = request.host_url.rstrip("/")
    target_url = f"{host_url}/c/{token}"

    qr = segno.make(target_url, error='m')
    import io
    svg_buffer = io.BytesIO()
    qr.save(svg_buffer, kind='svg', scale=4, border=2, dark="#0F766E")
    svg_str = svg_buffer.getvalue().decode("utf-8")

    return api_success({
        "enabled": enabled,
        "token": token,
        "url": target_url,
        "qr_svg": svg_str
    })


@bp.route("/qr-card/toggle", methods=["POST"])
@requires_role("patient")
def toggle_qr_card():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled", False))

    entry_repo.set_public_card_enabled(user["id"], enabled=enabled)

    audit.log(
        action="QR_CARD_TOGGLE",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason=f"Patient toggled public QR card {'ON' if enabled else 'OFF'}",
        method="system",
        ip=request.remote_addr
    )

    return api_success({"enabled": enabled})


@bp.route("/qr-card/regenerate", methods=["POST"])
@requires_role("patient")
def regenerate_qr_token():
    """Regenerate long-random token to invalidate previously printed cards."""
    import secrets
    user = get_current_user()
    new_token = secrets.token_hex(24)
    card = entry_repo.get_public_card(user["id"])
    enabled = bool(card["enabled"]) if card else False

    entry_repo.set_public_card_enabled(user["id"], enabled=enabled, new_token=new_token)

    audit.log(
        action="QR_CARD_REGENERATE",
        actor_id=user["id"],
        actor_role="patient",
        patient_id=user["id"],
        reason="Patient regenerated public QR card token",
        method="system",
        ip=request.remote_addr
    )

    return api_success({"token": new_token, "message": "New QR emergency token generated."})
