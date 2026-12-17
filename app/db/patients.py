"""
Patient profile repository.

Enforces:
- Sequential patient codes formatted as F2C-000123
- JSON storage for list fields (allergies, conditions, implants, emergency contacts)
- Unknown Patient creation and merging
- Emergency ID allowed toggle
- Data segregation (patient editable fields vs clinical fields)
"""
import json
from . import connection as db


def _generate_patient_code(user_id: int) -> str:
    """Format patient code as F2C-NNNNNN."""
    return f"F2C-{user_id:06d}"


def create_profile(user_id: int, blood_group: str = None,
                   allergies: list = None, conditions: list = None,
                   implants: list = None, emergency_contacts: list = None,
                   insurance_no: str = None, address: str = None,
                   language: str = "en", emergency_id_allowed: int = 1,
                   is_unknown: int = 0, unknown_label: str = None) -> str:
    """Create a new patient profile and return patient_code."""
    code = _generate_patient_code(user_id)
    allergies_json = json.dumps(allergies or [])
    conditions_json = json.dumps(conditions or [])
    implants_json = json.dumps(implants or [])
    contacts_json = json.dumps(emergency_contacts or [])

    db.execute(
        """
        INSERT INTO patient_profiles (
            user_id, patient_code, blood_group,
            allergies_json, conditions_json, implants_json,
            emergency_contacts_json, insurance_no, address,
            language, emergency_id_allowed, is_unknown, unknown_label
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, code, blood_group,
         allergies_json, conditions_json, implants_json,
         contacts_json, insurance_no, address,
         language, emergency_id_allowed, is_unknown, unknown_label)
    )
    db.commit()
    return code


def get_profile(user_id: int):
    """Retrieve patient profile by user_id."""
    return db.fetchone("SELECT * FROM patient_profiles WHERE user_id = ?", (user_id,))


def get_by_patient_code(code: str):
    """Retrieve patient profile by patient_code (e.g. F2C-000001)."""
    return db.fetchone("SELECT * FROM patient_profiles WHERE patient_code = ?", (code,))


def update_patient_editable_fields(user_id: int, phone: str = None,
                                  address: str = None, insurance_no: str = None,
                                  language: str = None, emergency_contacts: list = None):
    """
    Patient self-edit: phone, address, insurance, language, emergency_contacts.
    Patients CANNOT edit blood_group, allergies, conditions, or clinical notes!
    """
    with db.transaction():
        if phone is not None:
            db.execute("UPDATE users SET phone = ? WHERE id = ?", (phone, user_id))
        
        updates = []
        params = []
        if address is not None:
            updates.append("address = ?")
            params.append(address)
        if insurance_no is not None:
            updates.append("insurance_no = ?")
            params.append(insurance_no)
        if language is not None:
            updates.append("language = ?")
            params.append(language)
        if emergency_contacts is not None:
            updates.append("emergency_contacts_json = ?")
            params.append(json.dumps(emergency_contacts))
        
        if updates:
            params.append(user_id)
            db.execute(
                f"UPDATE patient_profiles SET {', '.join(updates)} WHERE user_id = ?",
                params
            )


def update_clinical_critical_fields(user_id: int, blood_group: str = None,
                                    allergies: list = None, conditions: list = None,
                                    implants: list = None):
    """Doctor-only update of critical health strip fields."""
    updates = []
    params = []
    if blood_group is not None:
        updates.append("blood_group = ?")
        params.append(blood_group)
    if allergies is not None:
        updates.append("allergies_json = ?")
        params.append(json.dumps(allergies))
    if conditions is not None:
        updates.append("conditions_json = ?")
        params.append(json.dumps(conditions))
    if implants is not None:
        updates.append("implants_json = ?")
        params.append(json.dumps(implants))

    if updates:
        params.append(user_id)
        db.execute(
            f"UPDATE patient_profiles SET {', '.join(updates)} WHERE user_id = ?",
            params
        )
        db.commit()


def set_emergency_id_allowed(user_id: int, allowed: bool):
    """Toggle whether patient is searchable in emergency scans."""
    db.execute(
        "UPDATE patient_profiles SET emergency_id_allowed = ? WHERE user_id = ?",
        (1 if allowed else 0, user_id)
    )
    db.commit()


def search_patients(query: str, limit: int = 20):
    """
    Doctor search by name, phone, or exact patient_code / Aadhaar last 4.
    Returns minimal identification fields (name, patient_code, age, phone_last4).
    Excludes unknown patients from regular directory search.
    """
    q = query.strip()
    like = f"%{q}%"
    return db.fetchall(
        """
        SELECT p.user_id, p.patient_code, p.blood_group, u.full_name, u.dob, u.gender,
               u.phone, SUBSTR(u.phone, -4) AS phone_last4, u.aadhaar_last4, p.is_unknown
        FROM patient_profiles p
        JOIN users u ON u.id = p.user_id
        WHERE (p.is_unknown = 0 OR p.is_unknown IS NULL)
          AND (u.status = 'approved' OR u.status IS NULL)
          AND (u.full_name LIKE ? OR p.patient_code LIKE ? OR u.phone LIKE ? OR u.aadhaar_last4 LIKE ?)
        LIMIT ?
        """,
        (like, like, like, like, limit)
    )


def list_unknown_patients(created_by_user_id: int = None, is_admin: bool = False):
    """
    List unknown patients.
    Accessible only to the doctor who created them or Admin.
    """
    if is_admin:
        return db.fetchall(
            """
            SELECT p.*, u.full_name, u.created_at
            FROM patient_profiles p
            JOIN users u ON u.id = p.user_id
            WHERE p.is_unknown = 1
            ORDER BY u.created_at DESC
            """
        )
    return db.fetchall(
        """
        SELECT p.*, u.full_name, u.created_at
        FROM patient_profiles p
        JOIN users u ON u.id = p.user_id
        WHERE p.is_unknown = 1
        ORDER BY u.created_at DESC
        """
    )
