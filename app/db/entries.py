"""
Clinical data repository:
- medical_entries (versioned, append-only: edits create a new row with incremented version)
- medications (prescriptions with active flag)
- reminders (patient medication reminders)
- correction_requests (patient requests on clinical data)
- public_cards (token-based public QR card)
"""
import json
from . import connection as db


# ----------------------------------------------------------------------------
# Medical Entries (Versioned, Append-Only)
# ----------------------------------------------------------------------------

def add_entry(patient_id: int, entry_type: str, content: dict,
              author_id: int, previous_version_id: int = None) -> int:
    """
    Add a medical entry.
    If editing an existing entry, pass previous_version_id to link version history.
    """
    content_json = json.dumps(content)
    version = 1
    if previous_version_id:
        prev = db.fetchone(
            "SELECT version FROM medical_entries WHERE id = ?",
            (previous_version_id,)
        )
        if prev:
            version = prev["version"] + 1

    return db.insert(
        """
        INSERT INTO medical_entries (
            patient_id, entry_type, content_json, author_id, version, previous_version_id
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (patient_id, entry_type, content_json, author_id, version, previous_version_id)
    )


def get_entries(patient_id: int, entry_type: str = None) -> list:
    """Get all medical entries for patient, with author details."""
    query = """
        SELECT e.*, u.full_name AS author_name, d.hospital AS author_hospital
        FROM medical_entries e
        JOIN users u ON u.id = e.author_id
        LEFT JOIN doctor_details d ON d.user_id = u.id
        WHERE e.patient_id = ?
    """
    params = [patient_id]
    if entry_type:
        query += " AND e.entry_type = ?"
        params.append(entry_type)
    query += " ORDER BY e.created_at DESC"
    return db.fetchall(query, params)


def get_latest_entries(patient_id: int) -> list:
    """
    Return only the latest version of each entry chain.
    Entries that have been superseded by a newer version (referenced by another entry's
    previous_version_id) are excluded.
    """
    return db.fetchall(
        """
        SELECT e.*, u.full_name AS author_name, d.hospital AS author_hospital
        FROM medical_entries e
        JOIN users u ON u.id = e.author_id
        LEFT JOIN doctor_details d ON d.user_id = u.id
        WHERE e.patient_id = ?
          AND e.id NOT IN (
              SELECT previous_version_id FROM medical_entries
              WHERE patient_id = ? AND previous_version_id IS NOT NULL
          )
        ORDER BY e.created_at DESC
        """,
        (patient_id, patient_id)
    )


def get_entry_history(entry_id: int) -> list:
    """Retrieve full revision chain leading up to or following entry_id."""
    return db.fetchall(
        """
        WITH RECURSIVE chain(id, patient_id, entry_type, content_json, author_id, version, previous_version_id, created_at) AS (
            SELECT id, patient_id, entry_type, content_json, author_id, version, previous_version_id, created_at
            FROM medical_entries WHERE id = ?
            UNION ALL
            SELECT m.id, m.patient_id, m.entry_type, m.content_json, m.author_id, m.version, m.previous_version_id, m.created_at
            FROM medical_entries m
            JOIN chain c ON m.id = c.previous_version_id
        )
        SELECT * FROM chain ORDER BY version ASC
        """,
        (entry_id,)
    )


# ----------------------------------------------------------------------------
# Medications
# ----------------------------------------------------------------------------

def add_medication(patient_id: int, name: str, prescribed_by: int,
                   dose: str = None, frequency: str = None, instructions: str = None,
                   start_date: str = None, end_date: str = None) -> int:
    """Add prescribed medication."""
    return db.insert(
        """
        INSERT INTO medications (
            patient_id, name, dose, frequency, instructions,
            start_date, end_date, prescribed_by, active
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
        """,
        (patient_id, name, dose, frequency, instructions,
         start_date, end_date, prescribed_by)
    )


def get_medications(patient_id: int, active_only: bool = False) -> list:
    """Fetch medications with doctor name."""
    query = """
        SELECT m.*, u.full_name AS doctor_name
        FROM medications m
        JOIN users u ON u.id = m.prescribed_by
        WHERE m.patient_id = ?
    """
    params = [patient_id]
    if active_only:
        query += " AND m.active = 1"
    query += " ORDER BY m.id DESC"
    return db.fetchall(query, params)


def stop_medication(med_id: int):
    """Mark a medication as inactive/stopped."""
    db.execute(
        "UPDATE medications SET active = 0, end_date = date('now') WHERE id = ?",
        (med_id,)
    )
    db.commit()


# ----------------------------------------------------------------------------
# Reminders
# ----------------------------------------------------------------------------

def add_reminder(patient_id: int, medicine: str, dose: str = None,
                 times: list = None, days: list = None) -> int:
    """Create a medication reminder."""
    times_json = json.dumps(times or [])
    days_json = json.dumps(days or [])
    return db.insert(
        """
        INSERT INTO reminders (patient_id, medicine, dose, times_json, days_json, active)
        VALUES (?, ?, ?, ?, ?, 1)
        """,
        (patient_id, medicine, dose, times_json, days_json)
    )


def get_reminders(patient_id: int, active_only: bool = True) -> list:
    """Get patient reminders."""
    query = "SELECT * FROM reminders WHERE patient_id = ?"
    params = [patient_id]
    if active_only:
        query += " AND active = 1"
    query += " ORDER BY id DESC"
    return db.fetchall(query, params)


def update_reminder(reminder_id: int, medicine: str = None, dose: str = None,
                    times: list = None, days: list = None, active: int = None):
    """Update or toggle reminder."""
    updates, params = [], []
    if medicine is not None:
        updates.append("medicine = ?")
        params.append(medicine)
    if dose is not None:
        updates.append("dose = ?")
        params.append(dose)
    if times is not None:
        updates.append("times_json = ?")
        params.append(json.dumps(times))
    if days is not None:
        updates.append("days_json = ?")
        params.append(json.dumps(days))
    if active is not None:
        updates.append("active = ?")
        params.append(active)

    if updates:
        params.append(reminder_id)
        db.execute(f"UPDATE reminders SET {', '.join(updates)} WHERE id = ?", params)
        db.commit()


def delete_reminder(reminder_id: int, patient_id: int):
    """Delete a reminder belonging to patient."""
    db.execute("DELETE FROM reminders WHERE id = ? AND patient_id = ?", (reminder_id, patient_id))
    db.commit()


# ----------------------------------------------------------------------------
# Correction Requests
# ----------------------------------------------------------------------------

def create_correction_request(patient_id: int, field_name: str, requested_text: str) -> int:
    """Patient reports an inaccuracy in medical data."""
    return db.insert(
        """
        INSERT INTO correction_requests (patient_id, field_name, requested_text, status)
        VALUES (?, ?, ?, 'open')
        """,
        (patient_id, field_name, requested_text)
    )


def get_correction_requests(patient_id: int = None, status: str = None) -> list:
    """Retrieve correction requests."""
    query = """
        SELECT c.*, p.patient_code, u.full_name AS patient_name,
               h.full_name AS handler_name
        FROM correction_requests c
        JOIN patient_profiles p ON p.user_id = c.patient_id
        JOIN users u ON u.id = c.patient_id
        LEFT JOIN users h ON h.id = c.handled_by
        WHERE 1=1
    """
    params = []
    if patient_id:
        query += " AND c.patient_id = ?"
        params.append(patient_id)
    if status:
        query += " AND c.status = ?"
        params.append(status)
    query += " ORDER BY c.created_at DESC"
    return db.fetchall(query, params)


def resolve_correction_request(request_id: int, doctor_id: int,
                               status: str, handler_note: str):
    """Doctor resolves or declines a correction request."""
    db.execute(
        """
        UPDATE correction_requests
        SET status = ?, handled_by = ?, handler_note = ?
        WHERE id = ?
        """,
        (status, doctor_id, handler_note, request_id)
    )
    db.commit()


def count_open_corrections() -> int:
    """Count open correction requests for doctor home badge."""
    row = db.fetchone("SELECT COUNT(*) AS cnt FROM correction_requests WHERE status = 'open'")
    return row["cnt"] if row else 0


# ----------------------------------------------------------------------------
# Public Cards (QR Emergency Card)
# ----------------------------------------------------------------------------

def get_public_card(patient_id: int):
    """Get public QR card record for patient."""
    return db.fetchone("SELECT * FROM public_cards WHERE patient_id = ?", (patient_id,))


def get_public_card_by_token(token: str):
    """Get public QR card record by token if enabled."""
    return db.fetchone(
        "SELECT * FROM public_cards WHERE token = ? AND enabled = 1",
        (token,)
    )


def get_entry_by_id(entry_id: int):
    """Fetch single medical entry by id."""
    return db.fetchone("SELECT * FROM medical_entries WHERE id = ?", (entry_id,))


def generate_public_card_token(patient_id: int) -> str:
    """Generate and store a new public QR card token for patient."""
    import secrets
    tok = secrets.token_hex(24)
    set_public_card_enabled(patient_id, enabled=True, new_token=tok)
    return tok


def set_public_card_enabled(patient_id: int, enabled: bool, new_token: str = None):
    """Enable/disable public QR card and optionally generate/regenerate token."""
    existing = get_public_card(patient_id)
    if existing:
        if new_token:
            db.execute(
                "UPDATE public_cards SET enabled = ?, token = ? WHERE patient_id = ?",
                (1 if enabled else 0, new_token, patient_id)
            )
        else:
            db.execute(
                "UPDATE public_cards SET enabled = ? WHERE patient_id = ?",
                (1 if enabled else 0, patient_id)
            )
    else:
        import secrets
        token = new_token or secrets.token_hex(24)
        db.execute(
            "INSERT INTO public_cards (patient_id, token, enabled) VALUES (?, ?, ?)",
            (patient_id, token, 1 if enabled else 0)
        )
    db.commit()
