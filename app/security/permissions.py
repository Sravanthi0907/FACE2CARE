"""
Route-level permission decorators and response envelopes.

Enforces server-side authorization:
- requires_auth: checks session validity & inactivity timeout
- requires_role: ensures current active role is authorized
- requires_approved_doctor: enforces Admin approval before clinical access
- requires_patient_self: restricts patient view to their own records only
- requires_admin: enforces Admin role
"""
import functools
import logging
from flask import request, redirect, url_for, jsonify, abort

from .auth import get_current_user, get_current_role, require_fresh_session, touch_session
from app.db import users as user_repo

logger = logging.getLogger(__name__)


def api_success(data: dict = None, status: int = 200):
    """Standard success JSON envelope: {"ok": true, "data": {...}}."""
    return jsonify({"ok": True, "data": data or {}}), status


def api_error(code: str, message: str, status: int = 400):
    """Standard error JSON envelope: {"ok": false, "error": {"code": ..., "message": ...}}."""
    return jsonify({"ok": False, "error": {"code": code, "message": message}}), status


def _is_api() -> bool:
    return request.path.startswith("/api/")


def _unauth(msg="Sign-in required"):
    if _is_api():
        return api_error("UNAUTHENTICATED", msg, 401)
    return redirect(url_for("pages.signin"))


def _forbidden(msg="Access forbidden"):
    if _is_api():
        return api_error("FORBIDDEN", msg, 403)
    abort(403)


def requires_auth(f):
    """Decorator checking authenticated session and inactivity timeout."""
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return _unauth()
        if not require_fresh_session():
            from app.security.auth import logout_user
            logout_user()
            return _unauth("Session timed out. Please sign in again.")
        touch_session()
        return f(*args, **kwargs)
    return wrapper


def requires_role(*roles):
    """Ensure active role is within allowed roles."""
    def decorator(f):
        @functools.wraps(f)
        @requires_auth
        def wrapper(*args, **kwargs):
            active_role = get_current_role()
            if active_role not in roles:
                return _forbidden(f"Action requires one of: {', '.join(roles)}")
            return f(*args, **kwargs)
        return wrapper
    return decorator


def requires_approved_doctor(f):
    """
    Ensure caller has doctor role AND is approved by Admin.
    Pending or rejected doctors receive 403 on all clinical routes.
    """
    @functools.wraps(f)
    @requires_auth
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if get_current_role() != "doctor":
            return _forbidden("Doctor role required.")
        if not user_repo.is_doctor_approved(user["id"]):
            return _forbidden("Doctor account is pending approval by Administrator.")
        return f(*args, **kwargs)
    return wrapper


def requires_admin(f):
    """Ensure caller has active role 'admin'."""
    @functools.wraps(f)
    @requires_auth
    def wrapper(*args, **kwargs):
        if get_current_role() != "admin":
            return _forbidden("Administrator role required.")
        return f(*args, **kwargs)
    return wrapper


def requires_patient_self(f):
    """Ensure patient only views/edits their own record."""
    @functools.wraps(f)
    @requires_auth
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if get_current_role() != "patient":
            return _forbidden("Patient role required.")
        pid = kwargs.get("patient_id")
        if pid is not None and int(pid) != user["id"]:
            return _forbidden("Patients can only access their own records.")
        return f(*args, **kwargs)
    return wrapper
