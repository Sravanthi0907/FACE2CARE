"""
Pages blueprint — HTML shell routes.

Each route renders an empty template shell. No patient data is included
in the response; the frontend JS fetches data from the API separately.
This keeps the shell cacheable and simplifies the server.
"""
import logging
from flask import Blueprint, render_template, redirect, url_for, request

from app.security.auth import get_current_user, get_current_role, switch_role, logout_user
from app.security.permissions import requires_auth
from app.db import users as user_repo, audit

bp = Blueprint("pages", __name__)
logger = logging.getLogger(__name__)


# ── Public pages ───────────────────────────────────────────────────────────

@bp.route("/")
def landing():
    return render_template("landing.html")


@bp.route("/signin")
def signin():
    portal = request.args.get("portal")
    if portal == "patient":
        return redirect(url_for("pages.signin_patient"))
    elif portal == "doctor":
        return redirect(url_for("pages.signin_doctor"))
    elif portal == "admin":
        return redirect(url_for("pages.signin_admin"))
    return render_template("signin_portal_chooser.html")


@bp.route("/signin/patient")
def signin_patient():
    return render_template("signin_patient.html")


@bp.route("/patient/face-signin")
@bp.route("/signin/patient-face")
def patient_face_signin():
    return render_template("patient_face_signin.html")


@bp.route("/signin/doctor")
def signin_doctor():
    return render_template("signin_doctor.html")


@bp.route("/signin/admin")
def signin_admin():
    return render_template("signin_admin.html")


@bp.route("/logout")
def logout():
    logout_user()
    return redirect(url_for("pages.signin"))


@bp.route("/register")
def register_step1():
    return render_template("register_step1.html")


@bp.route("/register/step2")
def register_step2():
    return render_template("register_step2.html")


@bp.route("/register/step3")
def register_step3():
    return render_template("register_step3.html")


@bp.route("/role-chooser")
def role_chooser():
    return render_template("role_chooser.html")


@bp.route("/waiting-approval")
def waiting_approval():
    return render_template("waiting_approval.html")


@bp.route("/about")
def about():
    return render_template("about.html")


@bp.route("/privacy-policy")
def privacy_policy():
    return render_template("privacy_policy.html")


@bp.route("/terms")
def terms():
    return render_template("terms.html")


# ── Patient pages ──────────────────────────────────────────────────────────

def _require_patient():
    user = get_current_user()
    if not user:
        return redirect(url_for("pages.signin_patient"))

    raw_user = user_repo.get_by_id(user["id"])
    db_user = dict(raw_user) if raw_user else None
    if not db_user or db_user.get("is_active") == 0 or db_user.get("status") in ("suspended", "rejected"):
        logout_user()
        return redirect(url_for("pages.signin_patient"))

    roles = user.get("roles", [])
    if "patient" not in roles:
        audit.log(
            action="UNAUTHORIZED_PORTAL_ACCESS",
            actor_id=user["id"],
            actor_role=get_current_role(),
            reason=f"Attempted to access Patient Portal without patient role (has {roles})",
            method="security_check",
            ip=request.remote_addr
        )
        if "doctor" in roles:
            return redirect(url_for("pages.doctor_home"))
        elif "admin" in roles:
            return redirect(url_for("pages.admin_overview"))
        return redirect(url_for("pages.signin"))

    if get_current_role() != "patient":
        switch_role("patient")
    return None


@bp.route("/patient/", strict_slashes=False)
@bp.route("/patient/dashboard", strict_slashes=False)
def patient_home():
    err = _require_patient()
    if err:
        return err
    return render_template("patient_home.html")


@bp.route("/patient/record", strict_slashes=False)
@bp.route("/patient/medical-records", strict_slashes=False)
@bp.route("/patient/medical-record", strict_slashes=False)
def patient_record():
    err = _require_patient()
    if err:
        return err
    return render_template("patient_record.html")


@bp.route("/patient/profile", strict_slashes=False)
def patient_profile():
    err = _require_patient()
    if err:
        return err
    return render_template("patient_profile.html")


@bp.route("/patient/reminders", strict_slashes=False)
def patient_reminders():
    err = _require_patient()
    if err:
        return err
    return render_template("patient_reminders.html")


@bp.route("/patient/health-card", strict_slashes=False)
@bp.route("/patient/healthcard", strict_slashes=False)
def patient_healthcard():
    err = _require_patient()
    if err:
        return err
    return render_template("patient_healthcard.html")


@bp.route("/patient/access-history", strict_slashes=False)
def patient_access_history():
    return redirect(url_for("pages.patient_home"))


@bp.route("/patient/privacy", strict_slashes=False)
def patient_privacy():
    return redirect(url_for("pages.patient_home"))


@bp.route("/patient/quick-details", strict_slashes=False)
@bp.route("/patient/quick_details", strict_slashes=False)
def patient_quick_details():
    err = _require_patient()
    if err:
        return err
    return render_template("patient_quick_details.html", hide_sidebar=True)


# ── Doctor pages ───────────────────────────────────────────────────────────

def _require_doctor():
    user = get_current_user()
    if not user:
        return redirect(url_for("pages.signin_doctor"))

    raw_user = user_repo.get_by_id(user["id"])
    db_user = dict(raw_user) if raw_user else None
    if not db_user or db_user.get("is_active") == 0 or db_user.get("status") in ("suspended", "rejected"):
        logout_user()
        return redirect(url_for("pages.signin_doctor"))

    roles = user.get("roles", [])
    if "doctor" not in roles:
        audit.log(
            action="UNAUTHORIZED_PORTAL_ACCESS",
            actor_id=user["id"],
            actor_role=get_current_role(),
            reason=f"Patient or Admin attempted to access Doctor Portal without doctor role (has {roles})",
            method="security_check",
            ip=request.remote_addr
        )
        if "patient" in roles:
            return redirect(url_for("pages.patient_home"))
        elif "admin" in roles:
            return redirect(url_for("pages.admin_overview"))
        return redirect(url_for("pages.signin"))

    if not user_repo.is_doctor_approved(user["id"]):
        audit.log(
            action="UNAPPROVED_DOCTOR_ACCESS_BLOCKED",
            actor_id=user["id"],
            actor_role="doctor",
            reason="Unapproved doctor attempted to access Doctor Portal",
            method="security_check",
            ip=request.remote_addr
        )
        return redirect(url_for("pages.waiting_approval"))

    if get_current_role() != "doctor":
        switch_role("doctor")
    return None


@bp.route("/doctor/", strict_slashes=False)
@bp.route("/doctor/dashboard", strict_slashes=False)
def doctor_home():
    err = _require_doctor()
    if err:
        return err
    return render_template("doctor_home.html")


@bp.route("/doctor/scan", strict_slashes=False)
def doctor_scan():
    err = _require_doctor()
    if err:
        return err
    return render_template("doctor_scan.html")


@bp.route("/doctor/scan-result", strict_slashes=False)
def doctor_scan_result():
    err = _require_doctor()
    if err:
        return err
    return render_template("doctor_scan_result.html")


@bp.route("/doctor/patients", strict_slashes=False)
@bp.route("/doctor/search", strict_slashes=False)
@bp.route("/doctor/patient", strict_slashes=False)
def doctor_patients():
    err = _require_doctor()
    if err:
        return err
    return render_template("doctor_patients.html")


@bp.route("/doctor/patient/<int:patient_id>", strict_slashes=False)
def doctor_patient_record(patient_id: int):
    err = _require_doctor()
    if err:
        return err
    mode = request.args.get("mode", "checkup")
    if mode == "emergency":
        return render_template("doctor_patient_emergency.html", patient_id=patient_id)
    return render_template("doctor_patient_checkup.html", patient_id=patient_id)


@bp.route("/doctor/patient/<int:patient_id>/emergency", strict_slashes=False)
def doctor_patient_emergency(patient_id: int):
    err = _require_doctor()
    if err:
        return err
    return render_template("doctor_patient_emergency.html", patient_id=patient_id)


@bp.route("/doctor/patient/<int:patient_id>/checkup", strict_slashes=False)
def doctor_patient_checkup(patient_id: int):
    err = _require_doctor()
    if err:
        return err
    return render_template("doctor_patient_checkup.html", patient_id=patient_id)


@bp.route("/doctor/patient/<path:subpath>", strict_slashes=False)
def doctor_patient_catchall(subpath):
    err = _require_doctor()
    if err:
        return err
    parts = subpath.strip("/").split("/")
    if parts and parts[0].isdigit():
        pid = int(parts[0])
        if len(parts) > 1 and parts[1] == "emergency":
            return render_template("doctor_patient_emergency.html", patient_id=pid)
        return render_template("doctor_patient_checkup.html", patient_id=pid)
    return redirect(url_for("pages.doctor_patients"))


@bp.route("/doctor/unknown-patient", strict_slashes=False)
@bp.route("/doctor/unknown", strict_slashes=False)
def doctor_unknown_patient():
    return redirect(url_for("pages.doctor_home"))


@bp.route("/doctor/corrections", strict_slashes=False)
def doctor_corrections():
    return redirect(url_for("pages.doctor_home"))


# ── Admin pages ────────────────────────────────────────────────────────────

def _require_admin():
    user = get_current_user()
    if not user:
        return redirect(url_for("pages.signin_admin"))

    raw_user = user_repo.get_by_id(user["id"])
    db_user = dict(raw_user) if raw_user else None
    if not db_user or db_user.get("is_active") == 0 or db_user.get("status") in ("suspended", "rejected"):
        logout_user()
        return redirect(url_for("pages.signin_admin"))

    roles = user.get("roles", [])
    if "admin" not in roles:
        audit.log(
            action="UNAUTHORIZED_ADMIN_ACCESS_BLOCKED",
            actor_id=user["id"],
            actor_role=get_current_role(),
            reason=f"Non-admin attempted to access Admin Portal (has {roles})",
            method="security_check",
            ip=request.remote_addr
        )
        if "doctor" in roles:
            return redirect(url_for("pages.doctor_home"))
        elif "patient" in roles:
            return redirect(url_for("pages.patient_home"))
        return redirect(url_for("pages.signin"))

    return None


@bp.route("/admin/", strict_slashes=False)
@bp.route("/admin/dashboard", strict_slashes=False)
def admin_overview():
    err = _require_admin()
    if err:
        return err
    return render_template("admin_overview.html")


@bp.route("/admin/approvals", strict_slashes=False)
def admin_approvals():
    err = _require_admin()
    if err:
        return err
    return render_template("admin_approvals.html")


@bp.route("/admin/audit", strict_slashes=False)
def admin_audit():
    err = _require_admin()
    if err:
        return err
    return render_template("admin_audit.html")


@bp.route("/admin/settings", strict_slashes=False)
def admin_settings():
    err = _require_admin()
    if err:
        return err
    return render_template("admin_settings.html")


@bp.route("/admin/data", strict_slashes=False)
def admin_data():
    err = _require_admin()
    if err:
        return err
    return render_template("admin_data.html")


@bp.route("/admin/merge", strict_slashes=False)
def admin_merge():
    return redirect(url_for("pages.admin_overview"))


# ── Public QR card ─────────────────────────────────────────────────────────

@bp.route("/c/<token>")
def public_qr_card(token: str):
    return render_template("public_qr_card.html", token=token)

