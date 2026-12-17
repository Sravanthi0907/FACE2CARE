"""
conftest.py — pytest fixtures for FACE2CARE.
"""
import os
import sys
import tempfile
import shutil
import time
from pathlib import Path

# Add face2care directory to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Generate test Fernet key and pepper
from cryptography.fernet import Fernet
os.environ["SECRET_KEY"] = "test-secret-key-for-face2care-unit-tests"
os.environ["FERNET_KEY"] = Fernet.generate_key().decode()
os.environ["AADHAAR_PEPPER"] = "test-aadhaar-pepper-32-chars-pad-test!"

# Create temporary directory for test DB and thumbs
TEST_DIR = tempfile.mkdtemp(prefix="face2care_test_")
TEST_DATA = Path(TEST_DIR) / "data"
TEST_DATA.mkdir(parents=True, exist_ok=True)
(TEST_DATA / "thumbs").mkdir(parents=True, exist_ok=True)
os.environ["DATA_DIR"] = str(TEST_DATA)

import pytest
from app import create_app, config as cfg
from app.db import connection as db_conn, users as user_repo, patients as pat_repo
from app.security.crypto import hmac_aadhaar


@pytest.fixture(scope="session", autouse=True)
def setup_test_env():
    """Session setup: configure paths and init schema."""
    cfg.DATA_DIR = TEST_DATA
    cfg.THUMBS_DIR = TEST_DATA / "thumbs"
    cfg.DATABASE_PATH = TEST_DATA / "face2care.db"
    
    # Initialize DB schema
    db_conn.apply_schema(cfg.DATABASE_PATH)
    
    yield
    
    # Teardown: clean up temp directory
    shutil.rmtree(TEST_DIR, ignore_errors=True)


@pytest.fixture()
def app():
    """Create Flask application configured for testing."""
    test_app = create_app({
        "TESTING": True,
        "SESSION_COOKIE_SECURE": False,
        "WTF_CSRF_ENABLED": False,
        "CSRF_ENABLED": False,
        "DATA_DIR": str(TEST_DATA),
    })
    return test_app


@pytest.fixture()
def client(app):
    """Test HTTP client per test."""
    with app.test_client() as c:
        yield c


@pytest.fixture()
def db(app):
    """Provide a database connection inside an app context."""
    with app.app_context():
        yield db_conn.get_db()


@pytest.fixture()
def create_user(app):
    """Factory fixture to create users with specific roles and attributes."""
    def _create(username, role="patient", status="approved", pin="123456",
                password=None, full_name="Test User", phone="9876543210",
                dob="1990-01-01", gender="M", aadhaar="123456789012"):
        with app.app_context():
            username_clean = username.strip().lower()
            existing = user_repo.get_by_username(username_clean)
            if existing:
                return existing["id"]

            aadhaar_h = hmac_aadhaar(aadhaar) if aadhaar else None
            aadhaar_l4 = aadhaar[-4:] if aadhaar else None
            
            uid = user_repo.create_user(
                username=username_clean,
                full_name=full_name,
                phone=phone,
                dob=dob,
                gender=gender,
                aadhaar_hash=aadhaar_h,
                aadhaar_last4=aadhaar_l4,
                pin=pin,
                password=password,
                status=status
            )
            user_repo.add_role(uid, role)
            
            if role == "doctor":
                user_repo.create_doctor_details(
                    user_id=uid,
                    licence_no="DOC-12345",
                    hospital="Apex Hospital",
                    department="Emergency Care",
                    is_dual_role=0
                )
            elif role == "patient":
                pat_repo.create_profile(
                    user_id=uid,
                    blood_group="O+",
                    allergies=["Penicillin"],
                    conditions=["Hypertension"],
                    emergency_contacts=[{"name": "Family Member", "phone": "9123456780"}]
                )
            return uid
    return _create


@pytest.fixture()
def admin_client(app, client, create_user):
    """Client authenticated as an Admin."""
    username = "admin_user"
    password = "AdminPassword123!"
    create_user(username=username, role="admin", password=password)
    
    with app.app_context():
        user = user_repo.get_by_username(username)
        uid = user["id"]

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["username"] = username
        sess["active_role"] = "admin"
        sess["roles"] = ["admin"]
        sess["last_active"] = time.time()
    return client


@pytest.fixture()
def doctor_client(app, client, create_user):
    """Client authenticated as an Approved Doctor."""
    username = "dr_approved"
    uid = create_user(username=username, role="doctor", status="approved", pin="112233")
    
    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["username"] = username
        sess["active_role"] = "doctor"
        sess["roles"] = ["doctor"]
        sess["last_active"] = time.time()
    return client


@pytest.fixture()
def unapproved_doctor_client(app, client, create_user):
    """Client authenticated as a Pending Doctor."""
    username = "dr_pending"
    uid = create_user(username=username, role="doctor", status="pending", pin="112233")
    
    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["username"] = username
        sess["active_role"] = "doctor"
        sess["roles"] = ["doctor"]
        sess["last_active"] = time.time()
    return client


@pytest.fixture()
def patient_client(app, client, create_user):
    """Client authenticated as an Enrolled Patient."""
    username = "patient_alice"
    uid = create_user(username=username, role="patient", status="approved", pin="654321")
    
    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["username"] = username
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]
        sess["last_active"] = time.time()
    return client
