"""
Admin Console API — Approvals, overview statistics, immutable audit logs, system settings, and database backups.
Blueprint prefix: /api/v1/admin
"""
import csv
import io
import logging
from datetime import datetime
from flask import Blueprint, request, Response, jsonify

from app.db import (
    users as user_repo,
    audit,
    settings as settings_repo,
    connection as db_conn,
    faces as face_repo,
    patients as pat_repo
)
from app.security.auth import get_current_user
from app.security.permissions import api_success, api_error, requires_admin
from app.face.gallery import load_gallery

bp = Blueprint("api_admin", __name__, url_prefix="/api/v1/admin")
logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------------
# Doctor Approvals Queue
# ----------------------------------------------------------------------------

@bp.route("/pending-doctors", methods=["GET"])
@requires_admin
def list_pending_doctors():
    """
    List doctors awaiting approval.
    Includes licence, hospital, department, dual-role badge, and doctor thumbnail.
    """
    doctors = user_repo.get_all_pending_doctors()
    results = []
    for d in doctors:
        results.append({
            "user_id": d["id"],
            "username": d["username"],
            "full_name": d["full_name"],
            "phone": d["phone"],
            "licence_no": d["licence_no"],
            "hospital": d["hospital"],
            "department": d["department"],
            "is_dual_role": bool(d["is_dual_role"]),
            "thumb_url": f"/thumbs/{d['thumb_file']}" if d["thumb_file"] else None,
            "created_at": d["created_at"]
        })
    return api_success({
        "pending_doctors": results,
        "doctors": results,
        "pending": results
    })


@bp.route("/doctor/<int:user_id>/approve", methods=["POST"])
@requires_admin
def approve_doctor(user_id: int):
    """Approve doctor registration."""
    admin = get_current_user()
    user_repo.approve_doctor(user_id, approved_by=admin["id"])

    audit.log(
        action="DOCTOR_APPROVED",
        actor_id=admin["id"],
        actor_role="admin",
        reason=f"Administrator approved doctor credentials for user id {user_id}",
        method="admin",
        details={"doctor_user_id": user_id},
        ip=request.remote_addr
    )
    return api_success({"message": "Doctor approved successfully."})


@bp.route("/doctor/<int:user_id>/reject", methods=["POST"])
@requires_admin
def reject_doctor(user_id: int):
    """Reject doctor registration (mandatory reason)."""
    admin = get_current_user()
    data = request.get_json(silent=True) or {}
    reason = (data.get("reason") or "").strip()
    if not reason:
        return api_error("VALIDATION", "Rejection reason is mandatory.")

    user_repo.reject_doctor(user_id, reason=reason, rejected_by=admin["id"])

    audit.log(
        action="DOCTOR_REJECTED",
        actor_id=admin["id"],
        actor_role="admin",
        reason=f"Administrator rejected doctor: {reason}",
        method="admin",
        details={"doctor_user_id": user_id, "rejection_reason": reason},
        ip=request.remote_addr
    )
    return api_success({"message": "Doctor application rejected."})


# ----------------------------------------------------------------------------
# System Overview Statistics
# ----------------------------------------------------------------------------

@bp.route("/stats", methods=["GET"])
@requires_admin
def get_stats():
    """
    Overview statistics:
    - total patients
    - approved doctors
    - scans today
    - pending doctor approvals
    - scan-limit alerts
    - PIN sign-ins
    """
    today_str = datetime.now().strftime("%Y-%m-%d")

    # Patients count
    row_pat = db_conn.fetchone("SELECT COUNT(*) AS cnt FROM patient_profiles WHERE is_unknown = 0")
    total_patients = row_pat["cnt"] if row_pat else 0

    # Approved doctors count
    row_doc = db_conn.fetchone("SELECT COUNT(*) AS cnt FROM doctor_details d JOIN users u ON u.id = d.user_id WHERE u.status = 'approved'")
    approved_doctors = row_doc["cnt"] if row_doc else 0

    # Audit log total entries count
    row_audit = db_conn.fetchone("SELECT COUNT(*) AS cnt FROM audit_log")
    total_audit_events = row_audit["cnt"] if row_audit else 0

    # Scans today
    row_scans = db_conn.fetchone("SELECT COUNT(*) AS cnt FROM audit_log WHERE action = 'ER_SCAN' AND timestamp >= ?", (today_str,))
    scans_today = row_scans["cnt"] if row_scans else 0

    # Pending approvals
    row_pend = db_conn.fetchone("SELECT COUNT(*) AS cnt FROM users WHERE status = 'pending'")
    pending_approvals = row_pend["cnt"] if row_pend else 0

    # Scan limit alerts
    row_alerts = db_conn.fetchone("SELECT COUNT(*) AS cnt FROM audit_log WHERE action = 'SCAN_LIMIT_EXCEEDED'")
    scan_alerts = row_alerts["cnt"] if row_alerts else 0

    # PIN sign-ins
    row_pins = db_conn.fetchone("SELECT COUNT(*) AS cnt FROM audit_log WHERE action = 'PIN_LOGIN_SUCCESS'")
    pin_signins = row_pins["cnt"] if row_pins else 0

    return api_success({
        "total_patients": total_patients,
        "patients": total_patients,
        "approved_doctors": approved_doctors,
        "doctors": approved_doctors,
        "total_audit_events": total_audit_events,
        "audit_count": total_audit_events,
        "scans_today": scans_today,
        "pending_approvals": pending_approvals,
        "pending_doctors": pending_approvals,
        "scan_limit_alerts": scan_alerts,
        "pin_signins": pin_signins,
        "demo_mode": settings_repo.get_bool("demo_mode", False)
    })


# ----------------------------------------------------------------------------
# Audit Log Query & CSV Export
# ----------------------------------------------------------------------------

@bp.route("/audit", methods=["GET"])
@requires_admin
def query_audit_logs():
    """Query immutable audit log with filters."""
    filters = {
        "actor_id": request.args.get("actor_id"),
        "patient_id": request.args.get("patient_id"),
        "action": request.args.get("action"),
        "method": request.args.get("method"),
        "date_from": request.args.get("date_from"),
        "date_to": request.args.get("date_to"),
    }
    limit = min(int(request.args.get("limit", 100)), 500)
    offset = int(request.args.get("offset", 0))

    logs = audit.get_logs(filters, limit=limit, offset=offset)
    total = audit.count_logs(filters)

    return api_success({
        "logs": [dict(l) for l in logs],
        "total": total,
        "limit": limit,
        "offset": offset
    })


@bp.route("/audit/export", methods=["GET"])
@requires_admin
def export_audit_csv():
    """Export filtered audit log to CSV format."""
    filters = {
        "action": request.args.get("action"),
        "method": request.args.get("method"),
        "date_from": request.args.get("date_from"),
        "date_to": request.args.get("date_to"),
    }
    logs = audit.get_logs(filters, limit=5000, offset=0)

    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(["ID", "Timestamp", "Actor ID", "Actor Name", "Actor Role", "Action",
                 "Patient ID", "Patient Code", "Reason", "Method", "Confidence", "Quality Flag", "IP", "Details"])

    for l in logs:
        cw.writerow([
            l["id"], l["timestamp"], l["actor_id"] or "", l["actor_name"] or "",
            l["actor_role"] or "", l["action"], l["patient_id"] or "",
            l["patient_code"] or "", l["reason"] or "", l["method"] or "",
            l["confidence"] or "", l["quality_flag"] or "", l["ip"] or "",
            l["details_json"] or ""
        ])

    audit.log(
        action="AUDIT_EXPORT_CSV",
        actor_id=get_current_user()["id"],
        actor_role="admin",
        reason="Administrator downloaded audit log CSV export",
        method="admin",
        ip=request.remote_addr
    )

    output = si.getvalue()
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename=face2care_audit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"}
    )


# ----------------------------------------------------------------------------
# System Settings (Thresholds, Timeouts, Demo Mode)
# ----------------------------------------------------------------------------

@bp.route("/settings", methods=["GET"])
@requires_admin
def get_settings():
    return api_success({"settings": settings_repo.get_all()})


@bp.route("/settings", methods=["POST"])
@requires_admin
def update_settings():
    admin = get_current_user()
    data = request.get_json(silent=True) or {}
    allowed_keys = {
        "strong_threshold", "possible_threshold", "login_pass_threshold",
        "login_retry_threshold", "dual_role_threshold", "ambiguity_gap",
        "session_timeout", "liveness_active_enabled", "demo_mode", "scan_hourly_limit"
    }

    updated = {}
    for k, v in data.items():
        if k in allowed_keys:
            settings_repo.set_value(k, str(v))
            updated[k] = v

    audit.log(
        action="SETTINGS_UPDATE",
        actor_id=admin["id"],
        actor_role="admin",
        reason="Administrator updated system settings and thresholds",
        method="admin",
        details={"updated": updated},
        ip=request.remote_addr
    )

    return api_success({"updated": updated, "message": "Settings updated."})


# ----------------------------------------------------------------------------
# Database Backup Download & Safe Reset
# ----------------------------------------------------------------------------

@bp.route("/backup", methods=["GET"])
@requires_admin
def download_backup():
    """
    Download a live database backup in Excel (.xlsx) format with a sheet for every database table.
    Supports optional format=db query parameter if raw SQLite snapshot is requested.
    """
    import sqlite3
    import tempfile
    from app import config as cfg
    from flask import send_file

    admin = get_current_user()
    db_path = cfg.DATABASE_PATH
    if not db_path.exists():
        return api_error("NOT_FOUND", "Database file not found.")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fmt = request.args.get("format", "xlsx").lower()

    if fmt in ("db", "sqlite"):
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        src = sqlite3.connect(str(db_path))
        dst = sqlite3.connect(tmp.name)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        audit.log(
            action="DATABASE_BACKUP",
            actor_id=admin["id"],
            actor_role="admin",
            reason="Administrator downloaded SQLite database backup",
            method="admin",
            ip=request.remote_addr
        )

        return send_file(
            tmp.name,
            as_attachment=True,
            download_name=f"face2care_backup_{ts}.db",
            mimetype="application/x-sqlite3"
        )

    # Default: Excel (.xlsx) format
    import openpyxl
    import pandas as pd
    from openpyxl.utils.dataframe import dataframe_to_rows

    src = sqlite3.connect(str(db_path))
    cursor = src.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    tables = [row[0] for row in cursor.fetchall()]

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    for tbl in tables:
        df = pd.read_sql_query(f'SELECT * FROM "{tbl}"', src)
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].apply(lambda x: f"<binary {len(x)} bytes>" if isinstance(x, (bytes, bytearray)) else x)
        ws = wb.create_sheet(title=tbl[:31])
        for r in dataframe_to_rows(df, index=False, header=True):
            ws.append(r)

    if not wb.sheetnames:
        wb.create_sheet(title="Empty")

    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    tmp.close()
    wb.save(tmp.name)
    src.close()

    audit.log(
        action="DATABASE_BACKUP",
        actor_id=admin["id"],
        actor_role="admin",
        reason="Administrator downloaded full database backup in Excel (.xlsx) format",
        method="admin",
        ip=request.remote_addr
    )

    return send_file(
        tmp.name,
        as_attachment=True,
        download_name=f"face2care_backup_{ts}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@bp.route("/reset", methods=["POST"])
@requires_admin
def admin_reset():
    """
    Wipe database and thumbnails.
    Allowed ONLY when demo_mode is ON ('1').
    Requires typing RESET and re-entering the admin password.
    Never deletes the admin account!
    """
    if not settings_repo.get_bool("demo_mode", False):
        return api_error("FORBIDDEN", "Database reset is only permitted when Demo Mode is enabled.", 403)

    admin = get_current_user()
    admin_user = user_repo.get_by_id(admin["id"])
    data = request.get_json(silent=True) or {}
    conf = (data.get("confirmation") or "").strip()
    password = data.get("password") or ""

    if conf != "RESET":
        return api_error("VALIDATION", "Confirmation requires typing 'RESET'.")
    if not user_repo.verify_admin_password(admin_user["username"], password):
        return api_error("BAD_CREDENTIALS", "Incorrect admin password confirmation.")

    # 1. Clear clinical tables while preserving the admin account
    with db_conn.transaction():
        db_conn.execute("DELETE FROM correction_requests")
        db_conn.execute("DELETE FROM reminders")
        db_conn.execute("DELETE FROM medications")
        db_conn.execute("DELETE FROM medical_entries")
        db_conn.execute("DELETE FROM public_cards")
        db_conn.execute("DELETE FROM patient_profiles")
        db_conn.execute("DELETE FROM doctor_details")
        db_conn.execute("DELETE FROM face_templates")
        db_conn.execute("DELETE FROM user_roles WHERE user_id != ?", (admin["id"],))
        db_conn.execute("DELETE FROM users WHERE id != ?", (admin["id"],))

    # 2. Clear thumbs
    from app import config as cfg
    if cfg.THUMBS_DIR.exists():
        for f in cfg.THUMBS_DIR.glob("*"):
            if f.is_file():
                f.unlink()

    load_gallery()

    audit.log(
        action="SYSTEM_RESET",
        actor_id=admin["id"],
        actor_role="admin",
        reason="Administrator executed demo system reset (admin preserved)",
        method="admin",
        ip=request.remote_addr
    )

    return api_success({"message": "System data reset successfully. Administrator account preserved."})
