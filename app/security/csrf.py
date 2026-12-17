"""
CSRF Protection.

Token is derived via HMAC-SHA256 from session ID and app SECRET_KEY.
Exempts /api/v1/face/quality (high-frequency camera preview check).
Checks request header 'X-CSRF-Token' or form/JSON 'csrf_token' on state-mutating requests.
"""
import hmac
import hashlib
import secrets
import logging
from flask import session, request, g, abort, current_app

logger = logging.getLogger(__name__)

CSRF_EXEMPT = {"/api/v1/face/quality"}


def generate_csrf_token() -> str:
    """Generate request-scoped CSRF token tied to the current session."""
    if "_csrf_secret" not in session:
        session["_csrf_secret"] = secrets.token_hex(16)
        session.modified = True

    sid = session["_csrf_secret"]
    app_secret = current_app.secret_key or "fallback-secret"
    if isinstance(app_secret, str):
        app_secret = app_secret.encode("utf-8")

    return hmac.new(app_secret, sid.encode("utf-8"), hashlib.sha256).hexdigest()


def validate_csrf_token(token: str) -> bool:
    """Validate CSRF token using constant-time comparison."""
    if not token or "_csrf_secret" not in session:
        return False
    expected = generate_csrf_token()
    return hmac.compare_digest(expected, str(token).strip())


def init_app(app):
    """Register before_request CSRF validation hook and context processor."""

    @app.before_request
    def check_csrf():
        # Skip if testing or CSRF disabled in config
        if current_app.config.get("TESTING") or not current_app.config.get("WTF_CSRF_ENABLED", True) or not current_app.config.get("CSRF_ENABLED", True):
            return

        # Only mutate methods require CSRF
        if request.method not in ("POST", "PUT", "DELETE", "PATCH"):
            return

        # Skip exempt endpoints
        if request.path in CSRF_EXEMPT:
            return

        # Extract token from header, form, or JSON
        token = request.headers.get("X-CSRF-Token")
        if not token and request.form:
            token = request.form.get("csrf_token")
        if not token and request.is_json:
            data = request.get_json(silent=True) or {}
            token = data.get("csrf_token")

        if not validate_csrf_token(token):
            logger.warning("CSRF token validation failed for %s %s", request.method, request.path)
            abort(403, description="CSRF token missing or invalid.")

    @app.context_processor
    def inject_csrf_token():
        try:
            tok = generate_csrf_token()
        except Exception:
            tok = ""
        g.csrf_token = tok
        return {"csrf_token": tok}
