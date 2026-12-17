"""
Authentication and session management.

Manages Flask signed session cookie:
- user_id, active_role, roles list, last_active timestamp
- Inactivity auto-logout after 15 minutes (configurable via settings)
- Role switcher for dual-role users (Doctor + Patient)
"""
import time
from flask import session
from app import config as cfg


def login_user(user_id: int, role: str, roles: list = None):
    """Establish authenticated user session."""
    session.clear()
    session["user_id"] = user_id
    session["active_role"] = role
    session["roles"] = roles or [role]
    session["last_active"] = time.time()
    session.permanent = True
    session.modified = True


def logout_user():
    """Clear session completely."""
    session.clear()


def get_current_user() -> dict | None:
    """Return dictionary of current user from session or None."""
    if "user_id" not in session:
        return None
    return {
        "id": session["user_id"],
        "role": session.get("active_role"),
        "roles": session.get("roles", []),
    }


def get_current_role() -> str | None:
    """Return currently active role."""
    return session.get("active_role")


def switch_role(new_role: str) -> bool:
    """
    Switch active view between 'patient' and 'doctor' for dual-role accounts.
    Returns True if role is held by user, False otherwise.
    """
    user_roles = session.get("roles", [])
    if new_role in user_roles:
        session["active_role"] = new_role
        session["last_active"] = time.time()
        session.modified = True
        return True
    return False


def require_fresh_session(max_age: int = None) -> bool:
    """Check if session is still active (not timed out)."""
    if "user_id" not in session:
        return False
    from app.db import settings as settings_repo
    timeout = max_age or settings_repo.get_int("session_timeout", cfg.SESSION_TIMEOUT)
    last = session.get("last_active", 0)
    if isinstance(last, (int, float)):
        return (time.time() - last) < timeout
    try:
        last_f = float(last)
        return (time.time() - last_f) < timeout
    except (ValueError, TypeError):
        return True


def touch_session():
    """Update last_active timestamp on every valid authenticated request."""
    if "user_id" in session:
        session["last_active"] = time.time()
        session.modified = True
