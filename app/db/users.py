"""
User repository.

Enforces:
- Parameterised SQL only
- Username stored in lowercase
- Password hash is ADMIN ONLY (Werkzeug generate_password_hash)
- Patient & Doctor authenticate via live face or 6-digit pin_hash
- User lockout tracking & failed attempts
- Doctor details & approval tracking
- Dual-role support via user_roles table
"""
from werkzeug.security import generate_password_hash, check_password_hash
from . import connection as db


def create_user(username: str, full_name: str, phone: str = None,
                dob: str = None, gender: str = None, aadhaar_hash: str = None,
                aadhaar_last4: str = None, pin: str = None,
                password: str = None, status: str = "approved") -> int:
    """Create user. Password is provided ONLY for admin accounts."""
    username = username.strip().lower()
    pw_hash = generate_password_hash(password) if password else None
    pin_hash = generate_password_hash(str(pin)) if pin else None

    return db.insert(
        """
        INSERT INTO users (
            username, full_name, phone, dob, gender,
            aadhaar_hash, aadhaar_last4, pin_hash, password_hash, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (username, full_name, phone, dob, gender,
         aadhaar_hash, aadhaar_last4, pin_hash, pw_hash, status)
    )


def get_by_id(user_id: int):
    """Retrieve user by integer ID."""
    return db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))


def get_by_username(username: str):
    """Retrieve user by lowercase username."""
    if not username:
        return None
    return db.fetchone("SELECT * FROM users WHERE username = ?", (username.strip().lower(),))


def get_by_username_or_phone(identifier: str, role: str = None):
    """Retrieve user by lowercase username OR phone number (supports 10-digit format). Optionally filtered by role."""
    if not identifier:
        return None
    val = identifier.strip()
    digits = "".join(filter(str.isdigit, val))

    if role:
        if len(digits) == 10:
            row = db.fetchone(
                """
                SELECT u.* FROM users u
                JOIN user_roles r ON r.user_id = u.id
                WHERE (u.phone = ? OR u.username = ?) AND r.role = ?
                """,
                (digits, val.lower(), role)
            )
            if row:
                return row
        row = db.fetchone(
            """
            SELECT u.* FROM users u
            JOIN user_roles r ON r.user_id = u.id
            WHERE (u.username = ? OR u.phone = ?) AND r.role = ?
            """,
            (val.lower(), val, role)
        )
        if row:
            return row

    if len(digits) == 10:
        row = db.fetchone("SELECT * FROM users WHERE phone = ? OR username = ?", (digits, val.lower()))
        if row:
            return row
    return db.fetchone("SELECT * FROM users WHERE username = ? OR phone = ?", (val.lower(), val))


def verify_admin_password(username: str, password: str):
    """Admin-only password verification. Supports username or phone number. Returns user row if valid and has admin role."""
    user = get_by_username_or_phone(username, role="admin")
    if not user or not user["password_hash"]:
        return None
    if check_password_hash(user["password_hash"], password):
        # Verify role is admin
        roles = get_roles(user["id"])
        if "admin" in roles:
            return user
    return None


def verify_pin(user_id: int, pin: str) -> bool:
    """Verify 6-digit PIN fallback for patient/doctor."""
    user = get_by_id(user_id)
    if not user or not user["pin_hash"]:
        return False
    return check_password_hash(user["pin_hash"], str(pin).strip())


def update_pin(user_id: int, new_pin: str):
    """Update user's 6-digit PIN."""
    pin_hash = generate_password_hash(str(new_pin).strip())
    db.execute("UPDATE users SET pin_hash = ? WHERE id = ?", (pin_hash, user_id))
    db.commit()


def update_status(user_id: int, status: str):
    """Update status (approved, rejected, pending, suspended)."""
    db.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
    db.commit()


def increment_failed_attempts(user_id: int):
    """Increment failed attempts count."""
    db.execute(
        "UPDATE users SET failed_attempts = failed_attempts + 1 WHERE id = ?",
        (user_id,)
    )
    db.commit()


def reset_failed_attempts(user_id: int):
    """Reset failed attempts and unlock account."""
    db.execute(
        "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
        (user_id,)
    )
    db.commit()


def lock_account(user_id: int, locked_until_iso: str):
    """Lock user account until timestamp."""
    db.execute(
        "UPDATE users SET locked_until = ? WHERE id = ?",
        (locked_until_iso, user_id)
    )
    db.commit()


# ----------------------------------------------------------------------------
# Roles Management (user_roles table)
# ----------------------------------------------------------------------------

def add_role(user_id: int, role: str):
    """Add a role to user (patient, doctor, admin)."""
    db.execute(
        "INSERT OR IGNORE INTO user_roles (user_id, role) VALUES (?, ?)",
        (user_id, role)
    )
    db.commit()


def get_roles(user_id: int) -> list:
    """Return list of role strings for user."""
    rows = db.fetchall("SELECT role FROM user_roles WHERE user_id = ?", (user_id,))
    return [r["role"] for r in rows]


def has_role(user_id: int, role: str) -> bool:
    """Check if user has specific role."""
    row = db.fetchone(
        "SELECT 1 FROM user_roles WHERE user_id = ? AND role = ?",
        (user_id, role)
    )
    return row is not None


# ----------------------------------------------------------------------------
# Doctor Details & Approvals
# ----------------------------------------------------------------------------

def create_doctor_details(user_id: int, licence_no: str, hospital: str,
                          department: str, is_dual_role: int = 0):
    """Save doctor metadata upon registration."""
    db.execute(
        """
        INSERT INTO doctor_details (user_id, licence_no, hospital, department, is_dual_role)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, licence_no, hospital, department, is_dual_role)
    )
    db.commit()


def get_doctor_details(user_id: int):
    """Get doctor metadata."""
    return db.fetchone("SELECT * FROM doctor_details WHERE user_id = ?", (user_id,))


def approve_doctor(user_id: int, approved_by: int):
    """Approve a pending doctor."""
    with db.transaction():
        db.execute(
            """
            UPDATE doctor_details
            SET approved_by = ?, approved_at = datetime('now'), reject_reason = NULL
            WHERE user_id = ?
            """,
            (approved_by, user_id)
        )
        db.execute("UPDATE users SET status = 'approved' WHERE id = ?", (user_id,))


def reject_doctor(user_id: int, reason: str, rejected_by: int):
    """Reject a pending doctor."""
    with db.transaction():
        db.execute(
            """
            UPDATE doctor_details
            SET approved_by = ?, approved_at = datetime('now'), reject_reason = ?
            WHERE user_id = ?
            """,
            (rejected_by, reason, user_id)
        )
        db.execute("UPDATE users SET status = 'rejected' WHERE id = ?", (user_id,))


def get_all_pending_doctors() -> list:
    """List pending doctors for Admin approval queue."""
    return db.fetchall(
        """
        SELECT u.id, u.username, u.full_name, u.phone, u.created_at, u.status,
               d.licence_no, d.hospital, d.department, d.is_dual_role,
               f.thumb_file
        FROM users u
        JOIN doctor_details d ON d.user_id = u.id
        LEFT JOIN face_templates f ON f.user_id = u.id
        WHERE u.status = 'pending'
        ORDER BY u.created_at ASC
        """
    )


def is_doctor_approved(user_id: int) -> bool:
    """Verify if user has doctor role and user status is approved."""
    if not has_role(user_id, "doctor"):
        return False
    user = get_by_id(user_id)
    return user is not None and user["status"] == "approved"
