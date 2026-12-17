"""
Flask application factory.

Configures:
- SQLite database with WAL and foreign keys
- Preloaded YuNet face detector and SFace recogniser
- In-memory face gallery matrix
- CSRF protection and Session cookies (HttpOnly, SameSite=Lax)
- Security headers (CSP self-only, X-Frame-Options DENY, Referrer-Policy no-referrer)
- Cache-Control no-store on all clinical, patient, and API routes
- Authenticated, permission-checked thumbnail serving route (/thumbs/<filename>)
- Error handlers with JSON envelopes for /api/ and HTML shells for pages
"""
import os
import logging
from pathlib import Path
from flask import Flask, request, jsonify, render_template, send_from_directory, abort

from app import config as cfg

logger = logging.getLogger(__name__)


def create_app(test_config: dict = None) -> Flask:
    _load_dotenv()

    app = Flask(__name__, template_folder="templates", static_folder="static")

    # ------------------------------------------------------------------------
    # Core Flask Configuration
    # ------------------------------------------------------------------------
    app.secret_key = os.environ.get("SECRET_KEY", "dev-insecure-secret-key-32-bytes-long!")
    app.config.update({
        "DATABASE_PATH": str(cfg.DATABASE_PATH),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": False,
        "MAX_CONTENT_LENGTH": cfg.MAX_UPLOAD_BYTES,
    })

    if test_config:
        app.config.update(test_config)

    # ------------------------------------------------------------------------
    # Database Initialization
    # ------------------------------------------------------------------------
    from app.db.connection import init_app as init_db
    init_db(app)

    # ------------------------------------------------------------------------
    # Face Engine Models & In-Memory Gallery Preload
    # ------------------------------------------------------------------------
    from app.face.models import load_models
    models_ok = load_models(cfg.MODELS_DIR)
    if not models_ok:
        logger.warning(
            "Face models not found in %s. Run 'python manage.py download-models'.",
            cfg.MODELS_DIR
        )

    if models_ok:
        try:
            with app.app_context():
                from app.face.gallery import load_gallery
                load_gallery()
        except Exception as exc:
            logger.warning("Gallery preload failed (empty or uninitialized DB): %s", exc)

    # ------------------------------------------------------------------------
    # CSRF Protection & Global Template Context
    # ------------------------------------------------------------------------
    from app.security.csrf import init_app as init_csrf
    init_csrf(app)

    @app.context_processor
    def inject_auth_context():
        from app.security.auth import get_current_user, get_current_role
        user = get_current_user()
        role = get_current_role()
        path = request.path if request else ""
        portal = None
        if path.startswith("/patient/"):
            portal = "patient"
        elif path.startswith("/doctor/"):
            portal = "doctor"
        elif path.startswith("/admin/"):
            portal = "admin"
        return {
            "current_user": user,
            "current_role": role,
            "active_portal": portal,
        }

    # ------------------------------------------------------------------------
    # Blueprints Registration
    # ------------------------------------------------------------------------
    from app.api.auth import bp as api_auth_bp
    from app.api.face import bp as api_face_bp
    from app.api.patient import bp as api_patient_bp
    from app.api.clinical import bp as api_clinical_bp
    from app.api.admin import bp as api_admin_bp
    from app.api.public import bp as api_public_bp
    from app.pages import bp as pages_bp

    app.register_blueprint(api_auth_bp)
    app.register_blueprint(api_face_bp)
    app.register_blueprint(api_patient_bp)
    app.register_blueprint(api_clinical_bp)
    app.register_blueprint(api_admin_bp)
    app.register_blueprint(api_public_bp)
    app.register_blueprint(pages_bp)

    # ------------------------------------------------------------------------
    # Authenticated Thumbnail Route (/thumbs/<filename>)
    # Thumbnails live in data/thumbs/ (NOT in static/)
    # Admin CANNOT see patient thumbnails (only doctor thumbnails in approval queue)
    # Patients can only see their own thumbnail
    # Approved doctors can see patient thumbnails
    # ------------------------------------------------------------------------
    @app.route("/thumbs/<filename>")
    def serve_thumbnail(filename):
        from app.security.auth import get_current_user, get_current_role
        from app.db import connection as db_conn

        user = get_current_user()
        if not user:
            abort(401)

        role = get_current_role()
        row = db_conn.fetchone("SELECT user_id FROM face_templates WHERE thumb_file = ?", (filename,))
        if not row:
            abort(404)

        owner_id = row["user_id"]
        owner_roles_rows = db_conn.fetchall("SELECT role FROM user_roles WHERE user_id = ?", (owner_id,))
        owner_roles = [r["role"] for r in owner_roles_rows]

        # Role-based thumbnail access control
        if role == "admin":
            # Admin sees doctor thumbnails ONLY (inside approval queue), NEVER patient thumbnails
            if "doctor" not in owner_roles:
                abort(403)
        elif role == "doctor":
            # Approved doctor can see patient thumbnails during search/scan
            from app.db import users as user_repo
            if not user_repo.is_doctor_approved(user["id"]):
                abort(403)
        elif role == "patient":
            # Patients see ONLY their own thumbnail
            if user["id"] != owner_id:
                abort(403)
        else:
            abort(403)

        return send_from_directory(str(cfg.THUMBS_DIR), filename, mimetype="image/jpeg")

    # ------------------------------------------------------------------------
    # Template Context Processors
    # ------------------------------------------------------------------------
    @app.context_processor
    def inject_globals():
        from app.security.auth import get_current_user, get_current_role
        user = get_current_user()
        role = get_current_role()
        path = request.path

        # Determine active portal strictly from URL path or user role
        portal = None
        if path.startswith("/patient") and not path.startswith("/patient/face-signin"):
            portal = "patient"
        elif path.startswith("/doctor"):
            portal = "doctor"
        elif path.startswith("/admin"):
            portal = "admin"
        elif user:
            portal = role

        return {
            "current_user": user,
            "current_role": role,
            "active_portal": portal,
        }

    # ------------------------------------------------------------------------
    # Security Headers & Cache-Control
    # ------------------------------------------------------------------------
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=self"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )

        # Cache-Control: no-store on all pages and API displaying patient data
        path = request.path
        if (path.startswith("/api/") or
                path.startswith("/patient/") or
                path.startswith("/doctor/") or
                path.startswith("/admin/") or
                path.startswith("/thumbs/")):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"

        return response

    # ------------------------------------------------------------------------
    # HTTP Error Handlers
    # ------------------------------------------------------------------------
    @app.errorhandler(400)
    def bad_request(e):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": {"code": "VALIDATION", "message": str(e)}}), 400
        return render_template("errors/404.html", message="Bad Request"), 400

    @app.errorhandler(401)
    def unauthorized(e):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": {"code": "UNAUTHENTICATED", "message": "Sign-in required"}}), 401
        return render_template("errors/403.html", message="Sign-in required"), 401

    @app.errorhandler(403)
    def forbidden(e):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": str(e)}}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": {"code": "NOT_FOUND", "message": "Resource not found"}}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(429)
    def rate_limited(e):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": {"code": "RATE_LIMITED", "message": "Too many attempts"}}), 429
        return render_template("errors/403.html", message="Rate limited. Please wait."), 429

    @app.errorhandler(500)
    def server_error(e):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": {"code": "SERVER", "message": "Internal server error"}}), 500
        return render_template("errors/404.html", message="Internal Server Error"), 500

    return app


def _load_dotenv():
    """Load .env key-value pairs without requiring external libraries."""
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        try:
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
        except Exception:
            pass
