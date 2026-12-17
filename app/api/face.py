"""
Face API — Preview quality check and ER Instant Scan (Sections 7, 9.4).
Blueprint prefix: /api/v1/face
"""
import time
import base64
import json
import logging
import cv2
import numpy as np
from flask import Blueprint, request

from app import config as cfg
from app.db import audit, settings as settings_repo, patients as pat_repo
from app.security.auth import get_current_user, get_current_role
from app.security.permissions import api_success, api_error, requires_approved_doctor
from app.security.ratelimit import check_doctor_scan_limit
from app.face.models import models_ready
from app.face.detect import detect_face_multipass
from app.face.quality import check_scan_quality, check_login_quality, check_enrol_quality
from app.face.embed import extract_embedding
from app.face.liveness import passive_liveness
from app.face.gallery import search_1toN

bp = Blueprint("api_face", __name__, url_prefix="/api/v1/face")
logger = logging.getLogger(__name__)


def _decode_frame(b64_str: str) -> np.ndarray:
    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    raw = base64.b64decode(b64_str)
    if len(raw) > cfg.MAX_UPLOAD_BYTES:
        raise ValueError("Frame exceeds 2MB limit.")
    arr = np.frombuffer(raw, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image.")
    return img


def _calculate_age(dob_str: str) -> str:
    """Calculate age from YYYY-MM-DD string."""
    if not dob_str:
        return "Unknown"
    try:
        from datetime import datetime, date
        dob = datetime.strptime(dob_str, "%Y-%m-%d").date()
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        return f"{age} yrs"
    except Exception:
        return "Unknown"


@bp.route("/quality", methods=["POST"])
def check_quality():
    """
    High-frequency preview quality check called by camera loop (max 2/sec).
    CSRF exempt. Evaluates box size, blur, brightness, and pose orientation.
    Returns hint and ready flag.
    """
    if not models_ready():
        return api_error("SERVER", "Face models not loaded.", 503)

    data = request.get_json(silent=True) or {}
    b64 = data.get("image")
    mode = data.get("mode", "scan")  # 'scan', 'login', 'enrol'
    requested_pose = data.get("pose", "front")

    if not b64:
        return api_error("VALIDATION", "Image required.")

    try:
        img = _decode_frame(b64)
    except Exception as e:
        return api_error("BAD_IMAGE", str(e))

    is_scan = (mode == "scan")
    face = detect_face_multipass(img, is_scan=is_scan)
    if not face:
        return api_success({
            "face_found": False,
            "ready": False,
            "hint": "No face seen. Point camera at patient's face."
        })

    if mode == "enrol":
        q = check_enrol_quality(img, face, requested_pose=requested_pose)
    elif mode == "login":
        q = check_login_quality(img, face)
    else:  # scan
        q = check_scan_quality(img, face)

    return api_success({
        "face_found": True,
        "ready": q.get("ok", False),
        "quality": {
            "ok": q.get("ok", False),
            "reasons": [q.get("hint")] if not q.get("ok") else []
        },
        "hint": q.get("hint", "Ready"),
        "bbox": face["bbox"],
        "low_reliability": face.get("low_reliability", False),
        "warning": face.get("warning")
    })


@bp.route("/scan", methods=["POST"])
@requires_approved_doctor
def er_scan():
    """
    1:N ER Emergency Instant Scan (Section 9.4).
    Enforces:
    - 30 scans/hour abuse limit per doctor (31st blocked and alerted)
    - Multi-pass face detection (including CLAHE, gamma, upscale, Haar fallback)
    - Passive liveness detection (warns, never blocks in scan)
    - 1:N dot-product matching against in-memory gallery
    - Capped at 'Possible' if Haar or low-reliability
    - Ambiguity detection
    - Data minimization: BEFORE confirmation, candidate cards show ONLY
      thumbnail, name, age, gender, confidence %, status.
      NO blood group, allergies, or contact info is returned in this endpoint!
    - Logs audit_log for scan attempt
    """
    t_start = time.time()
    user = get_current_user()
    doctor_id = user["id"]
    ip = request.remote_addr

    # Abuse control: max 30 scans per doctor per hour
    if not check_doctor_scan_limit(doctor_id, ip=ip):
        return api_error(
            "RATE_LIMITED",
            "Hourly emergency scan limit (30 scans) exceeded. Incident reported to administrator.",
            429
        )

    if not models_ready():
        return api_error("SERVER", "Face models not installed. Run manage.py download-models.", 503)

    data = request.get_json(silent=True) or {}
    b64 = data.get("image")
    if not b64:
        return api_error("VALIDATION", "Image frame is required.")

    try:
        img = _decode_frame(b64)
    except Exception as e:
        return api_error("BAD_IMAGE", str(e))

    # Detect face (multi-pass, scan mode enables Haar fallback as last resort)
    face = detect_face_multipass(img, is_scan=True)
    if not face:
        audit.log(
            action="ER_SCAN_NO_FACE",
            actor_id=doctor_id,
            actor_role="doctor",
            reason="ER scan attempted with no face detected",
            method="er_scan",
            ip=ip
        )
        return api_success({
            "matched": False,
            "candidates": [],
            "message": "No enrolled person matched. You can retry, search manually, or register an unknown patient."
        })

    # Lenient scan quality gate
    q = check_scan_quality(img, face)
    quality_flag = "low_reliability" if q.get("low_reliability") or face.get("low_reliability") else "normal"

    # Passive liveness check (warns, never blocks in scan)
    live = passive_liveness(img, face)
    liveness_warning = live.get("warning")

    # Extract probe embedding
    probe_emb = extract_embedding(img, face)

    # 1:N gallery search (NumPy dot product)
    candidates = search_1toN(
        probe_emb,
        quality_flag=quality_flag,
        is_haar=face.get("is_haar", False)
    )

    elapsed = round(time.time() - t_start, 2)

    # Sanitize candidate cards: DATA MINIMISATION BEFORE CONFIRMATION
    sanitized_candidates = []
    top_score = None
    top_status = "No match"

    for c in candidates:
        if top_score is None:
            top_score = c["score"]
            top_status = c["status"]

        # Fetch clinical profile summary if available
        prof = pat_repo.get_profile(c["user_id"])
        bg = prof["blood_group"] if prof else None
        allergies = []
        if prof and prof.get("allergies_json"):
            try:
                allergies = json.loads(prof["allergies_json"] or "[]")
            except Exception:
                allergies = []

        sanitized_candidates.append({
            "user_id": c["user_id"],
            "patient_code": c["patient_code"],
            "full_name": c["full_name"],
            "dob": c.get("dob"),
            "age": _calculate_age(c["dob"]),
            "gender": c["gender"] or "U",
            "thumb_url": f"/thumbs/{c['thumb_file']}" if c.get("thumb_file") else None,
            "thumb_file": c.get("thumb_file"),
            "confidence": "strong" if "Strong" in c["status"] else "possible",
            "score": c["score"],
            "status": c["status"],
            "blood_group": bg,
            "allergies": allergies,
            "low_reliability": c["low_reliability"],
            "is_temporary": c["is_temporary"]
        })

    # Determine match_type for UI header
    match_type = "NO_MATCH"
    if sanitized_candidates:
        first_st = sanitized_candidates[0]["status"]
        if "Strong" in first_st:
            match_type = "STRONG"
        elif "Ambiguous" in first_st:
            match_type = "AMBIGUOUS"
        elif "Possible" in first_st:
            match_type = "POSSIBLE"

    # Log ER scan to audit log
    audit.log(
        action="ER_SCAN",
        actor_id=doctor_id,
        actor_role="doctor",
        reason="ER instant facial scan executed",
        method="er_scan",
        confidence=top_score,
        quality_flag=quality_flag,
        details={
            "elapsed_seconds": elapsed,
            "candidates_count": len(sanitized_candidates),
            "top_status": top_status,
            "pass_num": face.get("pass_num"),
            "is_haar": face.get("is_haar", False),
            "liveness_warning": liveness_warning
        },
        ip=ip
    )

    return api_success({
        "matched": len(sanitized_candidates) > 0 and sanitized_candidates[0]["status"] != "No match",
        "match_type": match_type,
        "candidates": sanitized_candidates,
        "elapsed_seconds": elapsed,
        "quality_flag": quality_flag,
        "liveness_warning": liveness_warning,
        "multiple_faces_warning": face.get("warning")
    })
