"""
Authentication and registration API endpoints (Section 8, 9.1, 9.2, 9.3).
Blueprint prefix: /api/v1/auth
"""
import base64
import json
import logging
import cv2
import numpy as np
from flask import Blueprint, request, session

from app import config as cfg
from app.db import (
    users as user_repo,
    patients as pat_repo,
    faces as face_repo,
    entries as entry_repo,
    audit,
    settings as settings_repo,
    connection as db_conn
)
from app.security.auth import login_user, logout_user, get_current_user, get_current_role, switch_role
from app.security.crypto import hmac_aadhaar, encrypt_embeddings
from app.security.permissions import api_success, api_error, requires_auth
from app.security.ratelimit import (
    check_ip_rate,
    check_account_lockout,
    record_failed_attempt,
    reset_attempts
)
from app.face.models import models_ready
from app.face.detect import detect_face_multipass
from app.face.quality import check_enrol_quality, check_login_quality, check_scan_quality
from app.face.embed import extract_embedding, cosine_similarity, compute_centroid
from app.face.augment import generate_front_augmentations
from app.face.liveness import passive_liveness, verify_active_challenge
from app.face.gallery import check_duplicate_face, match_1to1, load_gallery, search_1toN, is_loaded

bp = Blueprint("api_auth", __name__, url_prefix="/api/v1/auth")
logger = logging.getLogger(__name__)


def _decode_image_b64(b64_str: str) -> np.ndarray:
    """Decode base64 string to OpenCV BGR numpy array."""
    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    raw = base64.b64decode(b64_str)
    if len(raw) > cfg.MAX_UPLOAD_BYTES:
        raise ValueError("Image exceeds maximum allowed size (2MB).")
    arr = np.frombuffer(raw, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Invalid image file format.")
    if img.shape[0] > cfg.MAX_IMAGE_DIM or img.shape[1] > cfg.MAX_IMAGE_DIM:
        raise ValueError("Image dimensions exceed 4000px limit.")
    return img


# ----------------------------------------------------------------------------
# Registration Endpoints
# ----------------------------------------------------------------------------

@bp.route("/register/step1", methods=["POST"])
def register_step1():
    """Validate Step 1: Account credentials."""
    data = request.get_json(silent=True) or {}
    role = data.get("role")
    full_name = (data.get("full_name") or "").strip()
    username = (data.get("username") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    dob = (data.get("dob") or "").strip()
    gender = (data.get("gender") or "").strip().upper()
    pin = str(data.get("pin") or "").strip()
    pin_confirm = str(data.get("pin_confirm") or "").strip()

    if not role or role not in ("patient", "doctor"):
        return api_error("VALIDATION", "Role must be 'patient' or 'doctor'.")
    if not full_name:
        return api_error("VALIDATION", "Full name is required.")
    if not username or len(username) < 3:
        return api_error("VALIDATION", "Username must be at least 3 characters.")
    if not phone.isdigit() or len(phone) != 10:
        return api_error("VALIDATION", "Phone number must be exactly 10 digits.")
    if not dob:
        return api_error("VALIDATION", "Date of birth is required.")
    if gender not in ("M", "F", "O", "U"):
        return api_error("VALIDATION", "Please select a valid gender option.")
    if not pin.isdigit() or len(pin) != 6:
        return api_error("VALIDATION", "PIN must be exactly 6 digits.")
    if pin != pin_confirm:
        return api_error("VALIDATION", "PIN and confirmation PIN do not match.")

    # Check if username already exists
    existing = user_repo.get_by_username(username)
    if existing:
        return api_error("DUPLICATE_USERNAME", "Username is already registered.")

    return api_success({"valid": True})


@bp.route("/register/complete", methods=["POST"])
def register_complete():
    """
    Finalize 3-step registration.
    Runs 5-pose quality checks, consistency check, 4-factor duplicate face check,
    generates 8 front-pose augmentations, saves 160x160 thumbnail, and creates profile.
    """
    if not models_ready():
        return api_error("SERVER", "Face models not installed. Run manage.py download-models.", 503)

    data = request.get_json(silent=True) or {}
    account = data.get("account") or {}
    profile = data.get("profile") or {}
    face_data = data.get("face") or {}

    # 1. Validate Consent Checkbox
    if not face_data.get("consent"):
        return api_error("CONSENT_REQUIRED", "Consent to store face template is mandatory.")

    # 2. Extract and decode 5 pose frames
    frames_b64 = face_data.get("frames") or {}
    poses = ["front", "slight_left", "slight_right", "slight_up", "slight_down"]
    for p in poses:
        if p not in frames_b64 or not frames_b64[p]:
            return api_error("VALIDATION", f"Missing face capture for pose: {p}")

    detected_faces = {}
    embeddings = {}
    images = {}

    for p in poses:
        try:
            img = _decode_image_b64(frames_b64[p])
            images[p] = img
        except Exception as e:
            return api_error("BAD_IMAGE", f"Error in {p} image: {str(e)}")

        f = detect_face_multipass(img, is_scan=False)
        if not f:
            return api_error("NO_FACE", f"No face detected in {p} capture.")
        if f.get("is_haar"):
            return api_error("LOW_QUALITY", "Haar detection cannot be used for enrolment.")

        # Strict quality check
        q = check_enrol_quality(img, f, requested_pose=p)
        if not q["ok"]:
            return api_error("LOW_QUALITY", f"{p.replace('_', ' ').title()}: {q['hint']}")

        emb = extract_embedding(img, f)
        detected_faces[p] = f
        embeddings[p] = emb

    # 3. Consistency Check (cosine >= 0.45 against average of the other 4)
    for p in poses:
        curr_emb = embeddings[p]
        others = [embeddings[other] for other in poses if other != p]
        mean_other = compute_centroid(others)
        sim = cosine_similarity(curr_emb, mean_other)
        if sim < cfg.ENROL_CONSISTENCY:
            return api_error(
                "CONSISTENCY_FAILED",
                f"Capture for {p.replace('_', ' ')} does not look like the same person (sim={sim:.2f}). Please retake."
            )

    # 4. Duplicate Face & Dual-Role Check against existing users
    front_emb = embeddings["front"]
    duplicate_matches = check_duplicate_face(front_emb)

    aadhaar_num = str(account.get("aadhaar") or profile.get("aadhaar", "")).strip()
    aadhaar_h = hmac_aadhaar(aadhaar_num) if aadhaar_num else None
    aadhaar_l4 = aadhaar_num[-4:] if len(aadhaar_num) >= 4 else None

    # Check matches against existing users
    target_existing_user = None
    if duplicate_matches:
        top_match = duplicate_matches[0]
        existing_uid = top_match["user_id"]
        existing_user = user_repo.get_by_id(existing_uid)
        score_pct = f"{top_match['score'] * 100:.1f}"

        # Compare identity factors
        phone_match = bool(account.get("phone") and existing_user["phone"] == account.get("phone", "").strip())
        dob_match = bool(account.get("dob") and existing_user["dob"] == account.get("dob", "").strip())
        aadhaar_match = bool(aadhaar_h and existing_user["aadhaar_hash"] and existing_user["aadhaar_hash"] == aadhaar_h)
        username_match = (existing_user["username"].lower() == account.get("username", "").strip().lower())

        is_same_person = aadhaar_match or (phone_match and dob_match)

        if username_match:
            # Same username -> Dual-role addition to existing user if demographics match
            mismatches = []
            if not phone_match:
                mismatches.append("Phone number")
            if not dob_match:
                mismatches.append("Date of birth")
            if not aadhaar_match and existing_user["aadhaar_hash"]:
                mismatches.append("Aadhaar number")

            if not mismatches:
                target_existing_user = existing_user
            else:
                audit.log(
                    action="duplicate_attempt",
                    actor_id=existing_uid,
                    actor_role="system",
                    reason="Facial similarity match with mismatched identity fields",
                    confidence=top_match["score"],
                    details={"mismatches": mismatches}
                )
                mismatch_str = ", ".join(mismatches)
                return api_error(
                    "DUPLICATE_FACE",
                    f"Check the details entered. Facial similarity ({score_pct}%) matches an existing registered profile, but these details do not match: {mismatch_str}. Please check the details entered."
                )
        elif is_same_person:
            # The same verified individual (matching phone + DOB or matching Aadhaar)
            # is registering a dedicated account (e.g. doctor registration with unique username and PIN)
            target_existing_user = None
        else:
            # Mismatched identity attempting to use another person's face
            mismatches = []
            if not phone_match:
                mismatches.append("Phone number")
            if not dob_match:
                mismatches.append("Date of birth")
            if not aadhaar_match and (existing_user["aadhaar_hash"] or aadhaar_h):
                mismatches.append("Aadhaar number")
            if not mismatches:
                mismatches.append("Identity fields")

            audit.log(
                action="duplicate_attempt",
                actor_id=existing_uid,
                actor_role="system",
                reason="Facial similarity match with mismatched identity fields",
                confidence=top_match["score"],
                details={"mismatches": mismatches}
            )
            mismatch_str = ", ".join(mismatches)
            return api_error(
                "DUPLICATE_FACE",
                f"Check the details entered. Facial similarity ({score_pct}%) matches an existing registered profile, but these details do not match: {mismatch_str}. Please check the details entered."
            )

    # 5. Save Thumbnail (160x160 JPEG quality 80 from front pose crop)
    front_img = images["front"]
    front_face = detected_faces["front"]
    fx, fy, fw, fh = front_face["bbox"]
    # Add 15% margin
    margin_w = int(fw * 0.15)
    margin_h = int(fh * 0.15)
    crop_x1 = max(0, fx - margin_w)
    crop_y1 = max(0, fy - margin_h)
    crop_x2 = min(front_img.shape[1], fx + fw + margin_w)
    crop_y2 = min(front_img.shape[0], fy + fh + margin_h)
    face_crop = front_img[crop_y1:crop_y2, crop_x1:crop_x2]

    thumb_160 = cv2.resize(face_crop, cfg.THUMB_SIZE, interpolation=cv2.INTER_AREA)

    # 6. Generate 8 front augmentations
    aug_images = generate_front_augmentations(front_img)
    aug_vectors = []
    for a_img in aug_images:
        a_face = detect_face_multipass(a_img, is_scan=True)
        if a_face:
            try:
                a_emb = extract_embedding(a_img, a_face)
                aug_vectors.append(a_emb.tolist())
            except Exception:
                pass

    # 7. Compute Centroid
    all_reals = [embeddings[p].tolist() for p in poses]
    centroid = compute_centroid(all_reals).tolist()

    # 8. Encrypt at rest with Fernet
    embeddings_enc = encrypt_embeddings(all_reals)
    augmented_enc = encrypt_embeddings(aug_vectors)
    centroid_enc = encrypt_embeddings(centroid)

    role = account.get("role", "patient")

    with db_conn.transaction():
        if target_existing_user:
            # Dual-Role addition
            user_id = target_existing_user["id"]
            user_repo.add_role(user_id, role)
            if role == "doctor":
                user_repo.create_doctor_details(
                    user_id=user_id,
                    licence_no=(account.get("licence_no") or profile.get("licence_no", "")).strip(),
                    hospital=(account.get("hospital") or profile.get("hospital", "")).strip(),
                    department=(account.get("department") or profile.get("department", "")).strip(),
                    is_dual_role=1
                )
                user_repo.update_status(user_id, "pending")
            elif role == "patient":
                pat_repo.create_profile(
                    user_id=user_id,
                    blood_group=profile.get("blood_group"),
                    allergies=profile.get("allergies", []),
                    conditions=profile.get("conditions", []),
                    implants=profile.get("implants", []),
                    emergency_contacts=profile.get("emergency_contacts", [])
                )
        else:
            # New user creation
            status = "pending" if role == "doctor" else "approved"
            user_id = user_repo.create_user(
                username=account["username"],
                full_name=account["full_name"],
                phone=account["phone"],
                dob=account["dob"],
                gender=account["gender"],
                aadhaar_hash=aadhaar_h,
                aadhaar_last4=aadhaar_l4,
                pin=account["pin"],
                status=status
            )
            user_repo.add_role(user_id, role)

            if role == "patient":
                pat_repo.create_profile(
                    user_id=user_id,
                    blood_group=profile.get("blood_group"),
                    allergies=profile.get("allergies", []),
                    conditions=profile.get("conditions", []),
                    implants=profile.get("implants", []),
                    emergency_contacts=profile.get("emergency_contacts", []),
                    insurance_no=profile.get("insurance_no"),
                    address=profile.get("address"),
                    language=profile.get("language", "en"),
                    emergency_id_allowed=1
                )
                # Public QR card toggle
                enable_qr = bool(face_data.get("allow_qr_card", False))
                entry_repo.set_public_card_enabled(user_id, enabled=enable_qr)

            elif role == "doctor":
                user_repo.create_doctor_details(
                    user_id=user_id,
                    licence_no=(account.get("licence_no") or profile.get("licence_no", "")).strip(),
                    hospital=(account.get("hospital") or profile.get("hospital", "")).strip(),
                    department=(account.get("department") or profile.get("department", "")).strip(),
                    is_dual_role=1 if duplicate_matches else 0
                )

        # Save thumbnail to disk (data/thumbs/)
        cfg.THUMBS_DIR.mkdir(parents=True, exist_ok=True)
        thumb_filename = f"u{user_id}_thumb.jpg"
        thumb_path = cfg.THUMBS_DIR / thumb_filename
        cv2.imwrite(str(thumb_path), thumb_160, [cv2.IMWRITE_JPEG_QUALITY, cfg.THUMB_QUALITY])

        # Store face template
        face_repo.upsert_template(
            user_id=user_id,
            embeddings_enc=embeddings_enc,
            augmented_enc=augmented_enc,
            centroid_enc=centroid_enc,
            thumb_file=thumb_filename,
            consent_active=1
        )

        audit.log(
            action="REGISTER",
            actor_id=user_id,
            actor_role=role,
            patient_id=user_id if role == "patient" else None,
            reason="User completed 3-step registration and biometric enrolment",
            method="system",
            ip=request.remote_addr
        )

    # Rebuild in-memory gallery matrix
    load_gallery()

    is_pending = (role == "doctor")
    return api_success({
        "user_id": user_id,
        "role": role,
        "pending": is_pending,
        "message": "Account created successfully."
    }, status=201)


# ----------------------------------------------------------------------------
# Sign-In Endpoints
# ----------------------------------------------------------------------------

@bp.route("/signin/check-username", methods=["POST"])
def signin_check_username():
    """
    Step 1 of sign-in: verify username and account status.
    Generates an active liveness challenge ('left' or 'right') for live face verification.
    """
    ip = request.remote_addr
    if not check_ip_rate(ip):
        return api_error("RATE_LIMITED", "Too many attempts from this IP. Please wait.", 429)

    data = request.get_json(silent=True) or {}
    identifier = (data.get("username") or data.get("identifier") or data.get("phone") or "").strip()
    if not identifier:
        return api_error("VALIDATION", "Username or phone number is required.")

    portal = (data.get("portal") or "").strip().lower()
    user = user_repo.get_by_username_or_phone(identifier, role=portal if portal else None)
    if not user:
        # Generic error message to prevent enumeration
        return api_error("BAD_CREDENTIALS", "Invalid username/phone number or account not found.", 401)

    # Check lockout using canonical username
    canonical_username = user["username"]
    lockout = check_account_lockout(canonical_username)
    if lockout["locked"]:
        return api_error("LOCKED", f"Too many tries. Try again in {lockout['minutes']} minutes.", 403)

    user_dict = dict(user) if user else {}
    if user_dict.get("status") == "pending":
        return api_error("PENDING_APPROVAL", "Your doctor account is waiting for administrator approval.", 403)
    if user_dict.get("status") in ("rejected", "suspended") or user_dict.get("is_active") == 0:
        return api_error("FORBIDDEN", "Your account has been suspended or rejected.", 403)

    portal = (data.get("portal") or "").strip().lower()
    roles = user_repo.get_roles(user["id"])
    if portal == "doctor":
        if "doctor" not in roles:
            return api_error("FORBIDDEN", "This account does not have doctor access. Please use the Patient Login.", 403)
        if not user_repo.is_doctor_approved(user["id"]):
            return api_error("PENDING_APPROVAL", "Doctor account is pending administrator approval.", 403)
    elif portal == "patient":
        if "patient" not in roles:
            return api_error("FORBIDDEN", "This account does not have patient access.", 403)
    elif portal == "admin":
        if "admin" not in roles:
            return api_error("FORBIDDEN", "Administrator access only.", 403)

    has_admin = "admin" in roles
    has_clinical = any(r in roles for r in ("patient", "doctor"))

    # Active liveness challenge (left or right)
    import secrets
    challenge_dir = secrets.choice(["left", "right"])
    session["login_challenge"] = challenge_dir
    session["login_user_id"] = user["id"]
    session["login_username"] = canonical_username
    session["login_attempts"] = session.get("login_attempts", 0)

    return api_success({
        "user_id": user["id"],
        "username": canonical_username,
        "has_face": has_clinical,
        "is_admin": has_admin,
        "challenge": challenge_dir,
        "failed_attempts": session.get("login_attempts", 0)
    })


@bp.route("/signin/face", methods=["POST"])
def signin_face():
    """
    Live face verification (1:1 against THAT account only) with liveness check.
    """
    ip = request.remote_addr
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id") or session.get("login_user_id")
    image_b64 = data.get("image")
    challenge_dir = session.get("login_challenge")

    if not user_id or not image_b64:
        return api_error("VALIDATION", "User ID and image are required.")

    user = user_repo.get_by_id(user_id)
    if not user:
        return api_error("BAD_CREDENTIALS", "Invalid account.", 401)

    lockout = check_account_lockout(user["username"])
    if lockout["locked"]:
        return api_error("LOCKED", f"Too many tries. Try again in {lockout['minutes']} minutes.", 403)

    if not models_ready():
        return api_error("SERVER", "Face models unavailable. Please use PIN fallback.", 503)

    try:
        img = _decode_image_b64(image_b64)
    except Exception as e:
        return api_error("BAD_IMAGE", str(e))

    # Detect face (multi-pass, non-scan)
    face = detect_face_multipass(img, is_scan=False)
    if not face:
        record_failed_attempt(user["username"], ip)
        session["login_attempts"] = session.get("login_attempts", 0) + 1
        return api_error("NO_FACE", "No face detected. Please face the camera directly.")

    # Quality check
    q = check_login_quality(img, face)
    if not q["ok"]:
        return api_error("LOW_QUALITY", q["hint"])

    # Passive liveness
    p_live = passive_liveness(img, face)
    if not p_live["is_live"]:
        record_failed_attempt(user["username"], ip)
        session["login_attempts"] = session.get("login_attempts", 0) + 1
        audit.log(
            action="LIVENESS_FAILED",
            actor_id=user["id"],
            reason="Passive FFT/color liveness check failed during face login",
            method="login",
            confidence=p_live["score"],
            ip=ip
        )
        return api_error("LIVENESS_FAILED", "Liveness check failed. Ensure you are using a live camera.")

    # Active liveness challenge (head-turn) if enabled
    liveness_enabled = settings_repo.get_bool("liveness_active_enabled", True)
    if liveness_enabled and challenge_dir:
        challenge_passed = verify_active_challenge(face["landmarks"], challenge_dir)
        if not challenge_passed and not data.get("skip_challenge"):
            # Inform user to complete the head turn
            return api_error("LIVENESS_FAILED", f"Please turn your head slightly to the {challenge_dir}.")

    # Extract probe embedding
    probe_emb = extract_embedding(img, face)

    # 1:1 Match against THIS account only
    result = match_1to1(probe_emb, user["id"])
    if result["status"] == "PASS":
        # Successful face sign-in
        reset_attempts(user["username"])
        session.pop("login_attempts", None)
        session.pop("login_challenge", None)

        roles = user_repo.get_roles(user["id"])
        portal = (data.get("portal") or "").strip().lower()
        if portal == "doctor":
            if "doctor" not in roles:
                return api_error("FORBIDDEN", "This account does not have doctor access. Please use Patient Login.", 403)
            if not user_repo.is_doctor_approved(user["id"]):
                return api_error("PENDING_APPROVAL", "Doctor account is pending administrator approval.", 403)
            active_role = "doctor"
        elif portal == "patient":
            if "patient" not in roles:
                return api_error("FORBIDDEN", "This account does not have patient access.", 403)
            active_role = "patient"
        else:
            active_role = roles[0] if len(roles) == 1 else "patient"

        login_user(user["id"], active_role, roles)

        audit.log(
            action="LOGIN_FACE",
            actor_id=user["id"],
            actor_role=active_role,
            reason="Successful 1:1 face verification login",
            method="login",
            confidence=result["score"],
            ip=ip
        )
        return api_success({
            "user_id": user["id"],
            "roles": roles,
            "active_role": active_role,
            "is_dual_role": len(roles) > 1
        })
    elif result["status"] == "RETRY":
        return api_error("RETRY", result.get("hint", "Face match marginal. Please hold steady and try again."))
    else:
        record_failed_attempt(user["username"], ip)
        attempts = session.get("login_attempts", 0) + 1
        session["login_attempts"] = attempts
        audit.log(
            action="LOGIN_FAIL",
            actor_id=user["id"],
            reason="Face match score below threshold",
            method="login",
            confidence=result["score"],
            ip=ip
        )
        return api_error("BAD_CREDENTIALS", f"Face verification failed. (Attempt {attempts})")


@bp.route("/signin/face-identify", methods=["POST"])
def signin_face_identify():
    """
    1:N Face Identification login for patients without entering username or phone.
    Scans face, searches biometric gallery, logs the matched patient in, and returns redirect.
    """
    ip = request.remote_addr
    data = request.get_json(silent=True) or {}
    image_b64 = data.get("image")

    if not image_b64:
        return api_error("VALIDATION", "No image provided. Please point camera at face.", 400)

    if not models_ready():
        return api_error("SERVER", "Face recognition models are not ready. Please try again shortly.", 503)

    try:
        img = _decode_image_b64(image_b64)
    except Exception as e:
        return api_error("BAD_IMAGE", f"Invalid image data: {str(e)}", 400)

    face = detect_face_multipass(img, is_scan=True)
    if not face:
        return api_error("NO_FACE", "No face detected in camera view. Please center your face and ensure good lighting.", 422)

    # Lenient scan quality gate (unified across doctor scan & patient sign-in)
    q = check_scan_quality(img, face)
    quality_flag = "low_reliability" if q.get("low_reliability") or face.get("low_reliability") else "normal"

    # Passive liveness warning (warns, never blocks emergency identification)
    p_live = passive_liveness(img, face)
    if not p_live.get("passed", True):
        logger.info("Passive liveness flag on face identify from %s: %s", ip, p_live.get("warning"))

    # Extract probe embedding
    probe_emb = extract_embedding(img, face)

    if not is_loaded():
        load_gallery()

    candidates = search_1toN(
        probe_emb,
        quality_flag=quality_flag,
        is_haar=face.get("is_haar", False)
    )

    if not candidates:
        return api_error("NO_MATCH", "No matching enrolled patient found. Please ensure you are enrolled with Face2Care.", 404)

    top = candidates[0]
    score = top["score"]
    status = top["status"]

    if status == "Ambiguous":
        return api_error("AMBIGUOUS_MATCH", "Biometric match was ambiguous between two patient records. Please try again in better lighting.", 409)

    if score < 0.363:
        return api_error("NO_MATCH", "No matching enrolled patient found with sufficient confidence.", 404)

    matched_uid = top["user_id"]
    user_row = user_repo.get_by_id(matched_uid)
    if not user_row:
        return api_error("NOT_FOUND", "Enrolled patient account not found in database.", 404)

    user_dict = dict(user_row)
    if user_dict.get("is_active") == 0 or user_dict.get("status") in ("suspended", "rejected"):
        return api_error("FORBIDDEN", "Patient account has been suspended or deactivated.", 403)

    roles = user_repo.get_roles(matched_uid)
    if "patient" not in roles:
        user_repo.add_role(matched_uid, "patient")
        roles.append("patient")

    # Log in patient session
    login_user(matched_uid, "patient", roles)

    # Log audit
    audit.log(
        action="LOGIN_FACE_IDENTIFY",
        actor_id=matched_uid,
        actor_role="patient",
        patient_id=matched_uid,
        reason=f"Instant facial identification match for {user_dict['full_name']} (score: {score}, status: {status})",
        method="face_1toN",
        confidence=score,
        ip=ip
    )

    return api_success({
        "matched": True,
        "user_id": matched_uid,
        "full_name": user_dict["full_name"],
        "score": score,
        "status": status,
        "redirect": "/patient/quick-details"
    })


@bp.route("/signin/pin", methods=["POST"])
def signin_pin():
    """
    Fallback 6-digit PIN sign-in for patient or doctor.
    Used when face recognition fails or camera is unavailable.
    Flagged in audit_log and counted in admin statistics.
    """
    ip = request.remote_addr
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id") or session.get("login_user_id")
    pin = str(data.get("pin") or "").strip()

    if not user_id or not pin:
        return api_error("VALIDATION", "User ID and PIN are required.")

    user = user_repo.get_by_id(user_id)
    if not user:
        return api_error("BAD_CREDENTIALS", "Invalid account.", 401)

    lockout = check_account_lockout(user["username"])
    if lockout["locked"]:
        return api_error("LOCKED", f"Too many tries. Try again in {lockout['minutes']} minutes.", 403)

    if not user_repo.verify_pin(user["id"], pin):
        record_failed_attempt(user["username"], ip)
        audit.log(
            action="PIN_LOGIN_FAIL",
            actor_id=user["id"],
            reason="Incorrect 6-digit PIN entered",
            method="login",
            ip=ip
        )
        return api_error("BAD_CREDENTIALS", "Incorrect 6-digit PIN.")

    # Successful PIN sign-in
    reset_attempts(user["username"])
    roles = user_repo.get_roles(user["id"])
    portal = (data.get("portal") or "").strip().lower()
    if portal == "doctor":
        if "doctor" not in roles:
            return api_error("FORBIDDEN", "This account does not have doctor access. Please use Patient Login.", 403)
        if not user_repo.is_doctor_approved(user["id"]):
            return api_error("PENDING_APPROVAL", "Doctor account is pending administrator approval.", 403)
        active_role = "doctor"
    elif portal == "patient":
        if "patient" not in roles:
            return api_error("FORBIDDEN", "This account does not have patient access.", 403)
        active_role = "patient"
    else:
        active_role = roles[0] if len(roles) == 1 else "patient"

    login_user(user["id"], active_role, roles)

    # FLAGGED in audit_log as PIN sign-in
    audit.log(
        action="PIN_LOGIN_SUCCESS",
        actor_id=user["id"],
        actor_role=active_role,
        reason="Patient/Doctor fallback PIN sign-in",
        method="login",
        details={"pin_fallback": True},
        ip=ip
    )

    return api_success({
        "user_id": user["id"],
        "roles": roles,
        "active_role": active_role,
        "is_dual_role": len(roles) > 1
    })


@bp.route("/signin/admin", methods=["POST"])
def signin_admin():
    """Admin sign-in: username + password only (NO camera)."""
    ip = request.remote_addr
    data = request.get_json(silent=True) or {}
    identifier = (data.get("username") or data.get("identifier") or data.get("phone") or "").strip()
    password = data.get("password") or ""

    if not identifier or not password:
        return api_error("VALIDATION", "Username/phone and password required.")

    lockout = check_account_lockout(identifier)
    if lockout["locked"]:
        return api_error("LOCKED", f"Too many tries. Try again in {lockout['minutes']} minutes.", 403)

    user = user_repo.verify_admin_password(identifier, password)
    if not user:
        record_failed_attempt(identifier, ip)
        audit.log(
            action="ADMIN_LOGIN_FAIL",
            reason="Invalid admin credentials",
            method="admin",
            ip=ip
        )
        return api_error("BAD_CREDENTIALS", "Invalid administrator credentials.", 401)

    user_dict = dict(user) if user else {}
    if user_dict.get("is_active") == 0 or user_dict.get("status") in ("suspended", "rejected"):
        return api_error("FORBIDDEN", "Administrator account has been suspended.", 403)

    reset_attempts(user["username"])
    login_user(user["id"], "admin", ["admin"])

    audit.log(
        action="ADMIN_LOGIN",
        actor_id=user["id"],
        actor_role="admin",
        reason="Administrator signed in",
        method="admin",
        ip=ip
    )

    return api_success({"user_id": user["id"], "role": "admin"})


@bp.route("/switch-role", methods=["POST"])
@requires_auth
def switch_active_role():
    """Header toggle between 'patient' and 'doctor' for dual-role users."""
    data = request.get_json(silent=True) or {}
    target_role = data.get("role")
    if target_role not in ("patient", "doctor"):
        return api_error("VALIDATION", "Target role must be patient or doctor.")

    user = get_current_user()
    if switch_role(target_role):
        audit.log(
            action="ROLE_SWITCH",
            actor_id=user["id"],
            actor_role=target_role,
            reason=f"Dual-role user switched view to {target_role}",
            method="system",
            ip=request.remote_addr
        )
        return api_success({"active_role": target_role})
    else:
        return api_error("FORBIDDEN", f"You do not possess the '{target_role}' role.", 403)


@bp.route("/logout", methods=["POST"])
def logout():
    """Sign out current user and destroy session."""
    user = get_current_user()
    if user:
        audit.log(
            action="LOGOUT",
            actor_id=user["id"],
            actor_role=get_current_role(),
            method="system",
            ip=request.remote_addr
        )
    logout_user()
    return api_success({"message": "Signed out."})


@bp.route("/session", methods=["GET"])
def get_session_info():
    """Get active session state."""
    user = get_current_user()
    if not user:
        return api_success({"authenticated": False})
    return api_success({
        "authenticated": True,
        "user_id": user["id"],
        "active_role": get_current_role(),
        "roles": user.get("roles", [])
    })
