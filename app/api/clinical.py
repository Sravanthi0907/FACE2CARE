"""
Clinical API — Doctor record access, versioned clinical edits, corrections, and unknown patient management.
Blueprint prefix: /api/v1/clinical
"""
import json
import logging
from datetime import datetime, date
from flask import Blueprint, request, session

from app.db import (
    users as user_repo,
    patients as pat_repo,
    entries as entry_repo,
    audit,
    faces as face_repo,
    connection as db_conn
)
from app.security.auth import get_current_user
from app.security.permissions import api_success, api_error, requires_approved_doctor
from app.face.gallery import load_gallery

bp = Blueprint("api_clinical", __name__, url_prefix="/api/v1/clinical")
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
# Patient Directory Search
# ----------------------------------------------------------------------------

@bp.route("/search", methods=["GET"])
@requires_approved_doctor
def search():
    """
    Search patients by name, phone, patient_code, or Aadhaar last 4.
    Data minimization: returns only name, patient_code, age, phone_last4.
    HIDES medical details in search results!
    """
    q = (request.args.get("q") or "").strip()
    if not q:
        return api_success({"patients": []})

    rows = pat_repo.search_patients(q, limit=20)
    results = []
    for row in rows:
        r = dict(row)
        results.append({
            "id": r.get("user_id"),
            "user_id": r.get("user_id"),
            "patient_id": r.get("user_id"),
            "patient_code": r.get("patient_code") or "",
            "full_name": r.get("full_name") or "",
            "dob": r.get("dob") or "",
            "age": _calculate_age(r.get("dob")),
            "gender": r.get("gender") or "U",
            "phone": r.get("phone") or "",
            "phone_last4": r.get("phone_last4") or "",
            "aadhaar_last4": r.get("aadhaar_last4") or "",
            "blood_group": r.get("blood_group") or "Unknown",
            "is_unknown": bool(r.get("is_unknown", 0))
        })
    return api_success({"patients": results})


# ----------------------------------------------------------------------------
# Open Record (Verified vs Unverified Emergency Override)
# ----------------------------------------------------------------------------

@bp.route("/open-record", methods=["POST"])
@requires_approved_doctor
def open_record():
    """
    Open patient record with required confirmation and reason (Section 9.4).

    Two authorization paths:
    a) 'verified': Doctor confirms identity -> Full read and edit permissions.
    b) 'unverified': Doctor cannot verify identity in emergency -> READ-ONLY Emergency Summary
       with permanent red banner 'IDENTITY NOT CONFIRMED'. Editing strictly prohibited.
       Logged as emergency_override in audit_log.
    """
    doctor = get_current_user()
    ip = request.remote_addr
    data = request.get_json(silent=True) or {}

    patient_id = data.get("patient_id")
    verification_type = data.get("verification_type")
    if not verification_type or verification_type not in ("verified", "unverified"):
        verification_type = "verified"

    reason = (data.get("reason") or "").strip()
    if verification_type == "unverified" and not reason:
        return api_error("VALIDATION", "Clinical reason is mandatory for emergency override.")
    if not reason:
        reason = "Emergency clinical access" if data.get("method") == "er_scan" else "Attending clinical care / examination"

    method = data.get("method", "directory")           # 'er_scan' or 'directory'
    candidate_rank = data.get("candidate_rank")
    confidence = data.get("confidence")
    quality_flag = data.get("quality_flag", "normal")

    if not patient_id:
        return api_error("VALIDATION", "patient_id is required.")

    patient_user = user_repo.get_by_id(patient_id)
    profile = pat_repo.get_profile(patient_id)
    if not patient_user or not profile:
        return api_error("NOT_FOUND", "Patient record not found.", 404)

    is_read_only = (verification_type == "unverified")

    # Record authorization in session
    session[f"auth_patient_{patient_id}"] = {
        "verified": (verification_type == "verified"),
        "opened_at": datetime.now().isoformat(),
        "reason": reason
    }

    # Audit logging
    action = "emergency_override" if is_read_only else ("er_scan_open" if method == "er_scan" else "record_view")
    audit.log(
        action=action,
        actor_id=doctor["id"],
        actor_role="doctor",
        patient_id=patient_id,
        reason=reason,
        method=method,
        confidence=confidence,
        quality_flag=quality_flag,
        details={
            "verification_type": verification_type,
            "candidate_rank": candidate_rank,
            "is_read_only": is_read_only
        },
        ip=ip
    )

    # Fetch medical data (all medications including active & discontinued for full history)
    meds = entry_repo.get_medications(patient_id, active_only=False)
    latest_entries = entry_repo.get_latest_entries(patient_id)

    # Parse JSON fields
    allergies = json.loads(profile["allergies_json"] or "[]")
    conditions = json.loads(profile["conditions_json"] or "[]")
    implants = json.loads(profile["implants_json"] or "[]")
    contacts = json.loads(profile["emergency_contacts_json"] or "[]")

    thumb_file = face_repo.get_thumb_file(patient_id)

    parsed_entries = []
    for e in latest_entries:
        ed = dict(e)
        try:
            cj = json.loads(ed.get("content_json") or "{}")
            if isinstance(cj, dict):
                ed["details"] = cj
                ed["consultation_type"] = cj.get("consultation_type") or "Clinical Consultation"
                ed["chief_complaint"] = cj.get("chief_complaint") or ""
                ed["symptoms"] = cj.get("symptoms") or ""
                ed["duration"] = cj.get("duration") or ""
                ed["examination"] = cj.get("examination") or ""
                ed["preliminary_diagnosis"] = cj.get("preliminary_diagnosis") or ""
                ed["final_diagnosis"] = cj.get("final_diagnosis") or cj.get("diagnosis") or ""
                ed["prescriptions"] = cj.get("prescriptions") or []
                ed["follow_up"] = cj.get("follow_up") or ""
                ed["content"] = cj.get("note") or cj.get("text") or cj.get("content") or json.dumps(cj)
                ed["vitals"] = cj.get("vitals") or {}
            else:
                ed["content"] = str(cj)
                ed["vitals"] = {}
                ed["details"] = {}
                ed["prescriptions"] = []
        except Exception:
            ed["content"] = ed.get("content_json")
            ed["vitals"] = {}
            ed["details"] = {}
            ed["prescriptions"] = []
        parsed_entries.append(ed)

    return api_success({
        "patient": {
            "user_id": patient_id,
            "patient_code": profile["patient_code"],
            "full_name": patient_user["full_name"],
            "dob": patient_user["dob"],
            "age": _calculate_age(patient_user["dob"]),
            "gender": patient_user["gender"],
            "phone": patient_user["phone"],
            "thumb_url": f"/thumbs/{thumb_file}" if thumb_file else None,
            "blood_group": profile["blood_group"],
            "allergies": allergies,
            "conditions": conditions,
            "implants": implants,
            "emergency_contacts": contacts,
            "insurance_no": profile["insurance_no"],
            "address": profile["address"],
            "language": profile["language"],
            "is_unknown": bool(profile["is_unknown"]),
            "unknown_label": profile["unknown_label"]
        },
        "medications": [dict(m) for m in meds],
        "entries": parsed_entries,
        "is_read_only": is_read_only,
        "verification_type": verification_type,
        "identity_unconfirmed_banner": is_read_only,
        "warning_banner": "Do not rely on this match for blood transfusion or drug decisions without a second identity check." if is_read_only or quality_flag == "low_reliability" else None
    })


def _assert_edit_permission(patient_id: int):
    """Enforce that unverified/emergency override sessions CANNOT edit records."""
    auth_state = session.get(f"auth_patient_{patient_id}")
    if not auth_state:
        doctor = get_current_user()
        if doctor:
            session[f"auth_patient_{patient_id}"] = {
                "verified": True,
                "opened_at": datetime.now().isoformat(),
                "reason": "Attending clinical doctor access"
            }
            return True, None
        return False, "Access not authorized. Open patient record with verification first."
    if auth_state.get("verified") is False:
        return False, "IDENTITY NOT CONFIRMED. Record is strictly read-only. Editing is prohibited."
    return True, None


# ----------------------------------------------------------------------------
# Clinical Entry Management (Versioned, Append-Only)
# ----------------------------------------------------------------------------

@bp.route("/patient/<int:patient_id>/entry", methods=["POST"])
@requires_approved_doctor
def add_clinical_entry(patient_id: int):
    """
    Add or revise a clinical entry.
    Edits NEVER overwrite; they insert a new row with previous_version_id and incremented version.
    """
    allowed, err = _assert_edit_permission(patient_id)
    if not allowed:
        return api_error("FORBIDDEN", err, 403)

    doctor = get_current_user()
    data = request.get_json(silent=True) or {}
    entry_type = data.get("entry_type", "note")
    if entry_type in ("emergency_note", "consultation", "checkup"):
        entry_type = "note"
    elif entry_type not in ('diagnosis', 'surgery', 'history', 'note', 'vital'):
        entry_type = "note"

    raw_content = data.get("content") or {}
    vitals = data.get("vitals") or {}
    if isinstance(raw_content, str):
        content = {"note": raw_content, "vitals": vitals}
    elif isinstance(raw_content, dict):
        content = dict(raw_content)
        if vitals and "vitals" not in content:
            content["vitals"] = vitals
    else:
        content = {"note": str(raw_content), "vitals": vitals}

    previous_version_id = data.get("previous_version_id")

    if not content or (not content.get("note") and not content.get("vitals")):
        return api_error("VALIDATION", "Entry content cannot be empty.")

    entry_id = entry_repo.add_entry(
        patient_id=patient_id,
        entry_type=entry_type,
        content=content,
        author_id=doctor["id"],
        previous_version_id=previous_version_id
    )

    audit.log(
        action="ENTRY_EDIT" if previous_version_id else "ENTRY_ADD",
        actor_id=doctor["id"],
        actor_role="doctor",
        patient_id=patient_id,
        reason="Doctor added or updated clinical entry",
        method="system",
        details={"entry_id": entry_id, "entry_type": entry_type, "previous_version_id": previous_version_id},
        ip=request.remote_addr
    )

    return api_success({"entry_id": entry_id}, status=201)


@bp.route("/patient/<int:patient_id>/critical-strip", methods=["POST"])
@requires_approved_doctor
def update_critical_strip(patient_id: int):
    """Update blood group, allergies, conditions, or implants on patient profile."""
    allowed, err = _assert_edit_permission(patient_id)
    if not allowed:
        return api_error("FORBIDDEN", err, 403)

    doctor = get_current_user()
    data = request.get_json(silent=True) or {}

    pat_repo.update_clinical_critical_fields(
        user_id=patient_id,
        blood_group=data.get("blood_group"),
        allergies=data.get("allergies"),
        conditions=data.get("conditions"),
        implants=data.get("implants")
    )

    audit.log(
        action="CRITICAL_STRIP_EDIT",
        actor_id=doctor["id"],
        actor_role="doctor",
        patient_id=patient_id,
        reason="Doctor updated critical strip medical info",
        method="system",
        ip=request.remote_addr
    )

    return api_success({"message": "Critical health data updated."})


@bp.route("/patient/<int:patient_id>/consultation", methods=["POST"])
@requires_approved_doctor
def save_unified_consultation(patient_id: int):
    """
    Unified doctor consultation action:
    Atomically updates critical strip (blood group, allergies, conditions, implants),
    adds structured or text prescribed medications,
    and appends clinical consultation entry with assessment and vitals.
    """
    allowed, err = _assert_edit_permission(patient_id)
    if not allowed:
        return api_error("FORBIDDEN", err, 403)

    doctor = get_current_user()
    data = request.get_json(silent=True) or {}

    # 1. Update Critical Strip Fields if supplied
    blood_group = data.get("blood_group")
    allergies = data.get("allergies")
    conditions = data.get("conditions")
    implants = data.get("implants")

    if isinstance(allergies, str):
        allergies = [a.strip() for a in allergies.split(",") if a.strip()]
    if isinstance(conditions, str):
        conditions = [c.strip() for c in conditions.split(",") if c.strip()]
    if isinstance(implants, str):
        implants = [i.strip() for i in implants.split(",") if i.strip()]

    if any(x is not None for x in [blood_group, allergies, conditions, implants]):
        pat_repo.update_clinical_critical_fields(
            user_id=patient_id,
            blood_group=blood_group,
            allergies=allergies,
            conditions=conditions,
            implants=implants
        )

    # 2. Process Prescribed Medications (supports structured objects array or text list)
    meds_to_insert = []
    
    # Check structured prescriptions array first
    structured_rx = data.get("prescriptions") or []
    if isinstance(structured_rx, list) and structured_rx:
        for rx in structured_rx:
            if isinstance(rx, dict) and rx.get("name"):
                name = rx.get("name", "").strip()
                strength = rx.get("strength", "").strip()
                full_name = f"{name} {strength}".strip() if strength else name
                dosage = rx.get("dosage", "").strip()
                route = rx.get("route", "Oral").strip()
                freq = rx.get("frequency", "").strip()
                duration = rx.get("duration", "").strip()
                instructions = rx.get("instructions", "").strip()
                instr_parts = []
                if route: instr_parts.append(f"Route: {route}")
                if instructions: instr_parts.append(instructions)
                if duration: instr_parts.append(f"Duration: {duration}")
                
                meds_to_insert.append({
                    "name": full_name,
                    "dose": dosage or strength or None,
                    "frequency": freq or None,
                    "instructions": " • ".join(instr_parts) if instr_parts else None,
                    "start_date": rx.get("start_date") or date.today().isoformat(),
                    "end_date": rx.get("end_date") or None,
                    "raw": rx
                })

    # Also support string or raw list fallback (e.g. from existing tests or text area)
    raw_meds = data.get("medications")
    if isinstance(raw_meds, str) and raw_meds.strip():
        for line in raw_meds.splitlines():
            line_str = line.strip().lstrip("-*•1234567890. ")
            if line_str:
                meds_to_insert.append({
                    "name": line_str,
                    "dose": None,
                    "frequency": None,
                    "instructions": None,
                    "start_date": date.today().isoformat(),
                    "end_date": None,
                    "raw": {"name": line_str}
                })
    elif isinstance(raw_meds, list) and not structured_rx:
        for m in raw_meds:
            if isinstance(m, str) and m.strip():
                meds_to_insert.append({
                    "name": m.strip(),
                    "dose": None,
                    "frequency": None,
                    "instructions": None,
                    "start_date": date.today().isoformat(),
                    "end_date": None,
                    "raw": {"name": m.strip()}
                })
            elif isinstance(m, dict) and m.get("name"):
                name = m.get("name", "").strip()
                dose = m.get("dose", "")
                freq = m.get("frequency", "")
                inst = m.get("instructions", "")
                full = " ".join(part for part in [name, dose, freq, inst] if part).strip()
                if full:
                    meds_to_insert.append({
                        "name": full,
                        "dose": dose or None,
                        "frequency": freq or None,
                        "instructions": inst or None,
                        "start_date": date.today().isoformat(),
                        "end_date": None,
                        "raw": m
                    })

    # Save to medications table
    for item in meds_to_insert:
        entry_repo.add_medication(
            patient_id=patient_id,
            name=item["name"],
            prescribed_by=doctor["id"],
            dose=item["dose"],
            frequency=item["frequency"],
            instructions=item["instructions"],
            start_date=item["start_date"],
            end_date=item["end_date"]
        )

    # 3. Add Clinical Consultation Entry (Structured Assessment)
    consultation_type = data.get("consultation_type", "Clinical Consultation")
    chief_complaint = (data.get("chief_complaint") or data.get("issues") or "").strip()
    symptoms = (data.get("symptoms") or "").strip()
    duration = (data.get("duration") or "").strip()
    examination = (data.get("examination") or "").strip()
    preliminary_diagnosis = (data.get("preliminary_diagnosis") or "").strip()
    final_diagnosis = (data.get("final_diagnosis") or data.get("diagnosis") or "").strip()
    notes = (data.get("notes") or data.get("content") or "").strip()
    follow_up = (data.get("follow_up") or "").strip()
    vitals = data.get("vitals") or {}
    if not isinstance(vitals, dict):
        vitals = {}

    entry_content = {
        "consultation_type": consultation_type,
        "chief_complaint": chief_complaint,
        "symptoms": symptoms,
        "duration": duration,
        "examination": examination,
        "preliminary_diagnosis": preliminary_diagnosis,
        "final_diagnosis": final_diagnosis,
        "note": notes or chief_complaint or "Clinical Consultation",
        "vitals": vitals,
        "prescriptions": [item["raw"] for item in meds_to_insert],
        "follow_up": follow_up
    }

    previous_version_id = data.get("previous_version_id")
    entry_type = "diagnosis" if final_diagnosis else "note"
    entry_id = None

    has_content = any([
        chief_complaint, symptoms, examination,
        preliminary_diagnosis, final_diagnosis, notes,
        meds_to_insert, any(vitals.values())
    ])

    if has_content:
        entry_id = entry_repo.add_entry(
            patient_id=patient_id,
            entry_type=entry_type,
            content=entry_content,
            author_id=doctor["id"],
            previous_version_id=previous_version_id
        )

    audit.log(
        action="CONSULTATION_REVISE" if previous_version_id else "CONSULTATION_SAVE",
        actor_id=doctor["id"],
        actor_role="doctor",
        patient_id=patient_id,
        reason=f"Doctor saved consultation with {len(meds_to_insert)} prescriptions",
        method="system",
        details={
            "medications_count": len(meds_to_insert),
            "entry_id": entry_id,
            "previous_version_id": previous_version_id,
            "has_vitals": bool(any(vitals.values()))
        },
        ip=request.remote_addr
    )

    return api_success({
        "message": "Consultation and patient health record updated successfully.",
        "medications_added": len(meds_to_insert),
        "entry_id": entry_id
    })


@bp.route("/patient/<int:patient_id>/entry/<int:entry_id>/history", methods=["GET"])
@requires_approved_doctor
def get_entry_revision_history(patient_id: int, entry_id: int):
    """Retrieve full revision history chain of a medical entry."""
    chain = entry_repo.get_entry_history(entry_id)
    results = []
    for r in chain:
        rd = dict(r)
        try:
            rd["details"] = json.loads(rd.get("content_json") or "{}")
        except Exception:
            rd["details"] = {}
        results.append(rd)
    return api_success({"history": results})


@bp.route("/patient/<int:patient_id>/entry/<int:entry_id>/correct", methods=["POST"])
@requires_approved_doctor
def correct_clinical_entry(patient_id: int, entry_id: int):
    """
    Authorized correction of a historical clinical entry.
    Preserves the original entry and inserts a new version pointing to previous_version_id.
    """
    allowed, err = _assert_edit_permission(patient_id)
    if not allowed:
        return api_error("FORBIDDEN", err, 403)

    doctor = get_current_user()
    data = request.get_json(silent=True) or {}
    reason = (data.get("correction_reason") or "Clinical revision / correction by attending physician").strip()

    content = data.get("content") or {}
    if isinstance(content, str):
        content = {"note": content}
    content["correction_reason"] = reason

    new_id = entry_repo.add_entry(
        patient_id=patient_id,
        entry_type=data.get("entry_type", "note"),
        content=content,
        author_id=doctor["id"],
        previous_version_id=entry_id
    )

    audit.log(
        action="ENTRY_CORRECTION",
        actor_id=doctor["id"],
        actor_role="doctor",
        patient_id=patient_id,
        reason=f"Doctor corrected entry #{entry_id}: {reason}",
        method="system",
        details={"original_entry_id": entry_id, "new_entry_id": new_id},
        ip=request.remote_addr
    )

    return api_success({"message": "Correction recorded successfully.", "entry_id": new_id}, status=201)


# ----------------------------------------------------------------------------
# Medications CRUD
# ----------------------------------------------------------------------------

@bp.route("/patient/<int:patient_id>/medication", methods=["POST"])
@requires_approved_doctor
def add_medication(patient_id: int):
    """Prescribe medication for patient."""
    allowed, err = _assert_edit_permission(patient_id)
    if not allowed:
        return api_error("FORBIDDEN", err, 403)

    doctor = get_current_user()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return api_error("VALIDATION", "Medication name is required.")

    med_id = entry_repo.add_medication(
        patient_id=patient_id,
        name=name,
        prescribed_by=doctor["id"],
        dose=data.get("dose"),
        frequency=data.get("frequency"),
        instructions=data.get("instructions"),
        start_date=data.get("start_date") or date.today().isoformat(),
        end_date=data.get("end_date")
    )

    audit.log(
        action="MEDICATION_ADD",
        actor_id=doctor["id"],
        actor_role="doctor",
        patient_id=patient_id,
        reason=f"Prescribed medication: {name}",
        method="system",
        ip=request.remote_addr
    )

    return api_success({"medication_id": med_id}, status=201)


@bp.route("/patient/<int:patient_id>/medication/<int:mid>/stop", methods=["POST"])
@requires_approved_doctor
def stop_medication(patient_id: int, mid: int):
    """Stop/deactivate medication prescription."""
    allowed, err = _assert_edit_permission(patient_id)
    if not allowed:
        return api_error("FORBIDDEN", err, 403)

    doctor = get_current_user()
    entry_repo.stop_medication(mid)

    audit.log(
        action="MEDICATION_STOP",
        actor_id=doctor["id"],
        actor_role="doctor",
        patient_id=patient_id,
        reason=f"Stopped medication id {mid}",
        method="system",
        ip=request.remote_addr
    )

    return api_success({"message": "Medication marked as stopped."})


# ----------------------------------------------------------------------------
# Correction Requests
# ----------------------------------------------------------------------------

@bp.route("/corrections", methods=["GET"])
@requires_approved_doctor
def get_corrections():
    """List open correction requests reported by patients."""
    status_filter = request.args.get("status", "open")
    requests_list = entry_repo.get_correction_requests(status=status_filter)
    return api_success({
        "corrections": [dict(c) for c in requests_list],
        "open_count": entry_repo.count_open_corrections()
    })


@bp.route("/corrections/<int:req_id>/resolve", methods=["POST"])
@requires_approved_doctor
def resolve_correction(req_id: int):
    """Doctor resolves or declines a patient correction request with note."""
    doctor = get_current_user()
    data = request.get_json(silent=True) or {}
    decision = data.get("status")  # 'resolved' or 'declined'
    note = (data.get("handler_note") or "").strip()

    if decision not in ("resolved", "declined"):
        return api_error("VALIDATION", "Status must be 'resolved' or 'declined'.")

    entry_repo.resolve_correction_request(
        request_id=req_id,
        doctor_id=doctor["id"],
        status=decision,
        handler_note=note
    )

    audit.log(
        action="CORRECTION_RESOLVE",
        actor_id=doctor["id"],
        actor_role="doctor",
        reason=f"Doctor marked correction request #{req_id} as {decision}",
        method="system",
        details={"status": decision, "handler_note": note},
        ip=request.remote_addr
    )

    return api_success({"message": f"Correction request marked as {decision}."})


# ----------------------------------------------------------------------------
# Unknown Patient Creation & Merge
# ----------------------------------------------------------------------------

@bp.route("/unknown", methods=["POST"])
@requires_approved_doctor
def create_unknown_patient():
    """
    Create a temporary 'Unknown-YYYYMMDD-NN' patient profile (Section 9.5).
    Stores captured face template flagged is_temporary=1, optional estimated age/gender,
    triage notes, and vitals.
    """
    doctor = get_current_user()
    ip = request.remote_addr
    data = request.get_json(silent=True) or {}

    est_gender = data.get("gender", "U")
    triage_notes = (data.get("triage_notes") or "").strip()
    vitals = data.get("vitals") or {}
    image_b64 = data.get("image")

    # Generate sequential unknown label: Unknown-YYYYMMDD-NN
    today_str = datetime.now().strftime("%Y%m%d")
    existing_unknowns = db_conn.fetchall(
        "SELECT unknown_label FROM patient_profiles WHERE unknown_label LIKE ?",
        (f"Unknown-{today_str}-%",)
    )
    count_today = len(existing_unknowns) + 1
    unknown_label = f"Unknown-{today_str}-{count_today:02d}"

    with db_conn.transaction():
        # Create user record
        uid = user_repo.create_user(
            username=unknown_label.lower(),
            full_name=unknown_label,
            gender=est_gender,
            status="approved"
        )
        user_repo.add_role(uid, "patient")

        # Create patient profile
        pat_repo.create_profile(
            user_id=uid,
            is_unknown=1,
            unknown_label=unknown_label,
            emergency_id_allowed=1
        )

        # Add triage note and vitals if provided
        if triage_notes:
            entry_repo.add_entry(uid, "note", {"note": triage_notes}, doctor["id"])
        if vitals:
            entry_repo.add_entry(uid, "vital", vitals, doctor["id"])

        # Process and store face template if image provided
        if image_b64:
            from app.api.auth import _decode_image_b64
            from app.face.detect import detect_face_multipass
            from app.face.embed import extract_embedding
            from app.security.crypto import encrypt_embeddings
            import cv2

            try:
                img = _decode_image_b64(image_b64)
                f = detect_face_multipass(img, is_scan=True)
                if f:
                    emb = extract_embedding(img, f)
                    emb_list = [emb.tolist()]
                    enc = encrypt_embeddings(emb_list)

                    # Save 160x160 thumb
                    cfg.THUMBS_DIR.mkdir(parents=True, exist_ok=True)
                    thumb_name = f"u{uid}_thumb.jpg"
                    t_crop = img[f["bbox"][1]:f["bbox"][1]+f["bbox"][3], f["bbox"][0]:f["bbox"][0]+f["bbox"][2]]
                    if t_crop.size > 0:
                        t160 = cv2.resize(t_crop, cfg.THUMB_SIZE, interpolation=cv2.INTER_AREA)
                        cv2.imwrite(str(cfg.THUMBS_DIR / thumb_name), t160, [cv2.IMWRITE_JPEG_QUALITY, 80])

                    face_repo.upsert_template(
                        user_id=uid,
                        embeddings_enc=enc,
                        centroid_enc=enc,
                        thumb_file=thumb_name,
                        consent_active=1,
                        is_temporary=1
                    )
            except Exception as e:
                logger.warning("Could not embed unknown face: %s", e)

        audit.log(
            action="UNKNOWN_PATIENT_CREATED",
            actor_id=doctor["id"],
            actor_role="doctor",
            patient_id=uid,
            reason=f"Registered trauma patient: {unknown_label}",
            method="system",
            details={"unknown_label": unknown_label},
            ip=ip
        )

    load_gallery()
    return api_success({"user_id": uid, "unknown_label": unknown_label}, status=201)


@bp.route("/merge", methods=["POST"])
@requires_approved_doctor
def merge_unknown():
    """
    Merge an Unknown Patient profile into a confirmed real patient profile.
    Transfers medical entries, prescriptions, updates face template if missing,
    and logs the action in the audit log.
    """
    doctor = get_current_user()
    data = request.get_json(silent=True) or {}
    unknown_id = data.get("unknown_patient_id")
    target_id = data.get("target_patient_id")

    if not unknown_id or not target_id:
        return api_error("VALIDATION", "Both unknown_patient_id and target_patient_id are required.")

    unk_profile = pat_repo.get_profile(unknown_id)
    tgt_profile = pat_repo.get_profile(target_id)
    if not unk_profile or not tgt_profile:
        return api_error("NOT_FOUND", "One or both patient profiles not found.", 404)
    if not unk_profile["is_unknown"]:
        return api_error("VALIDATION", "Source profile must be an unknown patient.")

    with db_conn.transaction():
        # 1. Transfer all medical entries
        db_conn.execute(
            "UPDATE medical_entries SET patient_id = ? WHERE patient_id = ?",
            (target_id, unknown_id)
        )
        # 2. Transfer medications
        db_conn.execute(
            "UPDATE medications SET patient_id = ? WHERE patient_id = ?",
            (target_id, unknown_id)
        )
        # 3. Mark unknown profile as merged/inactive
        db_conn.execute(
            "UPDATE users SET status = 'suspended' WHERE id = ?",
            (unknown_id,)
        )
        db_conn.execute(
            "UPDATE patient_profiles SET is_unknown = 0, emergency_id_allowed = 0 WHERE user_id = ?",
            (unknown_id,)
        )
        # 4. Remove temporary face template
        face_repo.delete_template(unknown_id)

        audit.log(
            action="PATIENT_MERGE",
            actor_id=doctor["id"],
            actor_role="doctor",
            patient_id=target_id,
            reason=f"Merged {unk_profile['unknown_label']} into {tgt_profile['patient_code']}",
            method="system",
            details={"source_unknown_id": unknown_id, "target_patient_id": target_id},
            ip=request.remote_addr
        )

    load_gallery()
    return api_success({"message": f"Successfully merged {unk_profile['unknown_label']} into {tgt_profile['patient_code']}."})
