"""
Audit log repository.

Strictly append-only table.
DB triggers raise an abort on any UPDATE or DELETE attempt.
Every record access, login, registration, scan, override, approval, or consent change
is logged here with full attribution.
"""
import json
import logging
from . import connection as db

logger = logging.getLogger(__name__)


def log(action: str, actor_id: int = None, actor_role: str = None,
        patient_id: int = None, reason: str = None,
        method: str = "system", confidence: float = None,
        quality_flag: str = None, details: dict = None, ip: str = None):
    """
    Append an audit log record.
    Never fails silently without logging error, but never crashes caller.
    """
    details_json = json.dumps(details) if isinstance(details, dict) else (details or "{}")
    try:
        return db.insert(
            """
            INSERT INTO audit_log (
                actor_id, actor_role, action, patient_id, reason,
                method, confidence, quality_flag, details_json, ip
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (actor_id, actor_role, action, patient_id, reason,
             method, confidence, quality_flag, details_json, ip)
        )
    except Exception as exc:
        logger.error("AUDIT LOG WRITE FAILURE: %s", exc)
        return None


def get_logs(filters: dict = None, limit: int = 100, offset: int = 0) -> list:
    """
    Query audit logs with optional filters:
    actor_id, patient_id, action, method, user_query, date_from, date_to
    """
    filters = filters or {}
    clauses = ["1=1"]
    params = []

    if filters.get("actor_id"):
        clauses.append("a.actor_id = ?")
        params.append(filters["actor_id"])
    if filters.get("patient_id"):
        clauses.append("a.patient_id = ?")
        params.append(filters["patient_id"])
    if filters.get("action"):
        clauses.append("a.action = ?")
        params.append(filters["action"])
    if filters.get("method"):
        clauses.append("a.method = ?")
        params.append(filters["method"])
    if filters.get("date_from"):
        clauses.append("a.timestamp >= ?")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("a.timestamp <= ?")
        params.append(filters["date_to"])

    where = " AND ".join(clauses)
    query = f"""
        SELECT a.*,
               u_actor.full_name AS actor_name,
               u_patient.full_name AS patient_name,
               p.patient_code
        FROM audit_log a
        LEFT JOIN users u_actor ON u_actor.id = a.actor_id
        LEFT JOIN patient_profiles p ON p.user_id = a.patient_id
        LEFT JOIN users u_patient ON u_patient.id = a.patient_id
        WHERE {where}
        ORDER BY a.timestamp DESC
        LIMIT ? OFFSET ?
    """
    params.extend([limit, offset])
    return db.fetchall(query, params)


def get_recent(limit: int = 10) -> list:
    """Return the most recent audit log entries."""
    return get_logs(limit=limit)


def count_logs(filters: dict = None) -> int:
    """Count audit rows matching filters."""
    filters = filters or {}
    clauses = ["1=1"]
    params = []

    if filters.get("actor_id"):
        clauses.append("actor_id = ?")
        params.append(filters["actor_id"])
    if filters.get("patient_id"):
        clauses.append("patient_id = ?")
        params.append(filters["patient_id"])
    if filters.get("action"):
        clauses.append("action = ?")
        params.append(filters["action"])
    if filters.get("method"):
        clauses.append("method = ?")
        params.append(filters["method"])

    where = " AND ".join(clauses)
    row = db.fetchone(f"SELECT COUNT(*) as cnt FROM audit_log WHERE {where}", params)
    return row["cnt"] if row else 0


def get_patient_access_history(patient_id: int, limit: int = 50) -> list:
    """
    Returns record access history specifically visible to the patient.
    Patients have the legal right under DPDP to see who accessed their health data.
    """
    return db.fetchall(
        """
        SELECT a.id, a.timestamp, a.action, a.reason, a.method,
               a.actor_role, u.full_name AS doctor_name, d.hospital, d.department
        FROM audit_log a
        LEFT JOIN users u ON u.id = a.actor_id
        LEFT JOIN doctor_details d ON d.user_id = a.actor_id
        WHERE a.patient_id = ?
          AND a.action IN ('er_scan_open', 'record_view', 'emergency_override', 'entry_edit', 'medication_change')
        ORDER BY a.timestamp DESC
        LIMIT ?
        """,
        (patient_id, limit)
    )
