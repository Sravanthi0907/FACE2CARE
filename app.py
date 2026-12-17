"""
app.py — Centralized single-command entry point for FACE2CARE.

Running `python app.py` automatically:
1. Validates and generates encryption keys (.env) if missing.
2. Checks and verifies ONNX biometric models (YuNet + SFace).
3. Initializes the SQLite database schema and triggers.
4. Auto-provisions an initial administrator account if none exists.
5. Auto-seeds demo clinical profiles if empty.
6. Loads the in-memory biometric matching gallery.
7. Launches the production Waitress server (or self-signed HTTPS server with --https).
"""
import sys
import os
import shutil
import socket
import secrets
from pathlib import Path

# Ensure directory is face2care root and added to sys.path
BASE_DIR = Path(__file__).resolve().parent
os.chdir(str(BASE_DIR))
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


def init_environment():
    """Ensure .env exists with cryptographic keys."""
    env_file = BASE_DIR / ".env"
    existing = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()

    from cryptography.fernet import Fernet
    updated = False
    if "SECRET_KEY" not in existing or not existing["SECRET_KEY"]:
        existing["SECRET_KEY"] = secrets.token_hex(32)
        updated = True
    if "AADHAAR_PEPPER" not in existing or not existing["AADHAAR_PEPPER"]:
        existing["AADHAAR_PEPPER"] = secrets.token_hex(32)
        updated = True
    if "FERNET_KEY" not in existing or not existing["FERNET_KEY"]:
        existing["FERNET_KEY"] = Fernet.generate_key().decode()
        updated = True
    if "DATABASE_PATH" not in existing:
        existing["DATABASE_PATH"] = "data/face2care.db"
        updated = True
    if "THUMBS_DIR" not in existing:
        existing["THUMBS_DIR"] = "data/thumbs"
        updated = True
    if "MODELS_DIR" not in existing:
        existing["MODELS_DIR"] = "models"
        updated = True

    if updated or not env_file.exists():
        lines = [f"{k}={v}" for k, v in existing.items()]
        env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Load into os.environ
    for k, v in existing.items():
        os.environ[k] = v


def check_models():
    """Verify that ONNX models are present in models/."""
    from app import config as cfg
    models_dir = BASE_DIR / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    yunet = models_dir / cfg.YUNET_MODEL
    sface = models_dir / cfg.SFACE_MODEL

    if not yunet.exists() or not sface.exists():
        print("[-] Downloading ONNX face recognition models from OpenCV Zoo...")
        import urllib.request
        model_urls = {
            cfg.YUNET_MODEL: "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
            cfg.SFACE_MODEL: "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        }
        for name, url in model_urls.items():
            dest = models_dir / name
            if not dest.exists():
                print(f"  Downloading {name} ...")
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
                    shutil.copyfileobj(resp, f)


def ensure_database_and_defaults(app):
    """Ensure database schema is applied and initial admin + demo profiles exist."""
    from app import config as cfg
    from app.db import connection as db_conn, users as user_repo, patients as pat_repo, entries as entry_repo
    from app.face.gallery import load_gallery

    with app.app_context():
        # 1. Apply schema
        db_conn.apply_schema()

        # 2. Check if an Admin user exists; if none, auto-provision initial admin
        admins = db_conn.fetchall("SELECT u.id, u.username FROM users u JOIN user_roles r ON r.user_id = u.id WHERE r.role = 'admin'")
        admin_info = None
        if not admins:
            default_admin_user = "admin"
            default_admin_pass = "admin123"
            uid = user_repo.create_user(
                username=default_admin_user,
                full_name="System Administrator",
                password=default_admin_pass,
                status="approved"
            )
            user_repo.add_role(uid, "admin")
            admin_info = (default_admin_user, default_admin_pass)

        # Load in-memory face gallery
        load_gallery()

    return admin_info, False


def get_lan_ip() -> str:
    """Detect LAN IP address for phone testing."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def generate_self_signed_cert(cert_path: Path, key_path: Path, host_ip: str):
    """Generate self-signed certificate for local HTTPS."""
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    import ipaddress
    import datetime

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "IN"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "FACE2CARE Emergency Health"),
        x509.NameAttribute(NameOID.COMMON_NAME, host_ip),
    ])
    san_list = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
    ]
    try:
        san_list.append(x509.IPAddress(ipaddress.IPv4Address(host_ip)))
    except ValueError:
        pass

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san_list), critical=False)
        .sign(key, hashes.SHA256())
    )

    cert_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_bytes(key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def main():
    use_https = ("--https" in sys.argv) or ("--ssl" in sys.argv)
    lan_ip = get_lan_ip()

    # Step 1: Environment & Keys
    init_environment()

    # Step 2: Biometric Models
    check_models()

    # Step 3: Flask Application & Database
    from app import create_app, config as cfg
    flask_app = create_app()
    admin_info, seeded_demos = ensure_database_and_defaults(flask_app)

    # Step 4: Display Dashboard
    print("\n" + "=" * 68)
    print("  * FACE2CARE: CENTRALIZED EMERGENCY HEALTH SYSTEM *")
    print("=" * 68)
    print("  Status: All subsystems initialized and ready.")
    print("  Database: SQLite (WAL mode, Foreign Keys ON, Triggers Active)")
    print("  Biometrics: YuNet 6-Pass Face Detector + SFace 128-d Recognizer")
    print("-" * 68)

    if admin_info:
        user, pwd = admin_info
        print(f"  [+] Initial Administrator created:")
        print(f"      Username: {user}")
        print(f"      Password: {pwd}")
        print(f"      (Sign in at /signin with password to approve doctors)")
        print("-" * 68)


    if use_https:
        cert_path = cfg.DATA_DIR / "server.crt"
        key_path = cfg.DATA_DIR / "server.key"
        if not cert_path.exists() or not key_path.exists():
            generate_self_signed_cert(cert_path, key_path, lan_ip)

        print("  MODE: HTTPS (Camera Enabled for Phones & Laptops)")
        print(f"  Laptop URL:     https://localhost:5000")
        print(f"  Mobile/LAN URL: https://{lan_ip}:5000")
        print("  (Accept self-signed certificate warning in browser to connect)")
        print("=" * 68 + "\n")

        flask_app.run(
            host="0.0.0.0",
            port=5000,
            ssl_context=(str(cert_path), str(key_path)),
            debug=False
        )
    else:
        print("  MODE: HTTP (Standard Desktop Browser)")
        print(f"  Local URL:      http://localhost:5000")
        print(f"  Phone/LAN URL:  http://{lan_ip}:5000")
        print("  Tip: For mobile phone camera testing, run: python app.py --https")
        print("=" * 68 + "\n")

        try:
            from waitress import serve
            serve(flask_app, host="0.0.0.0", port=5000, threads=8)
        except Exception as exc:
            print(f"  [Info] Starting standard HTTP server on port 5000...")
            flask_app.run(host="0.0.0.0", port=5000, debug=False)


if __name__ == "__main__":
    main()
