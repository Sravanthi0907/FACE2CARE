"""
Test UI flow, portal separation, navigation consistency, and authentication isolation.
"""
import pytest
from app.db import connection as db_conn, audit


def test_top_navigation_is_clean_and_minimal(client):
    """Req 1: Verify top bar has home icon, portal signin icon, mode toggle icon, and footer is removed."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")
    assert 'class="top-bar__nav"' not in html
    assert "FACE2CARE" in html
    assert "EMERGENCY CLINICAL DECISION SUPPORT" in html
    assert "Emergency Health Records" in html
    assert "At The Speed of Sight" in html
    assert "/patient/face-signin" in html
    # Navigation icons on public page: home, portal login icon (/signin), and mode toggle along with logo
    assert 'id="nav-home-btn"' in html
    assert 'id="nav-portal-signin-btn"' in html
    assert 'href="/signin"' in html
    assert 'id="theme-toggle-btn"' in html
    # Footer removed
    assert '<footer' not in html
    assert 'class="site-footer"' not in html
    # Ensure removed verbose promotional copy is gone
    assert "Evaluation & Demo Testing Guide" not in html
    assert "How FACE2CARE Works" not in html


def test_face_signin_and_quick_details_flow(client, create_user):
    """Test face-only signin page renders without username/phone, and quick-details renders for logged-in patient."""
    # 1. Face signin page renders cleanly
    res_face = client.get("/patient/face-signin")
    assert res_face.status_code == 200
    html_face = res_face.data.decode("utf-8")
    assert "Instant Facial Sign In" in html_face
    assert 'id="scan-video"' in html_face
    assert 'name="username"' not in html_face
    assert 'name="phone"' not in html_face

    # 2. Unauthenticated quick-details redirects to login
    res_unauth = client.get("/patient/quick-details")
    assert res_unauth.status_code == 302
    assert "/signin" in res_unauth.headers.get("Location", "")

    # 3. Authenticated patient can access quick-details
    username = "quick_patient_test"
    pin = "123456"
    uid = create_user(username=username, role="patient", pin=pin)

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]

    res_details = client.get("/patient/quick-details")
    assert res_details.status_code == 200
    html_details = res_details.data.decode("utf-8")
    assert "Emergency Patient Summary" in html_details
    assert "Blood Group" in html_details
    assert "Emergency Contacts" in html_details
    assert "Preferred Language" not in html_details
    assert "Residential Address" in html_details
    assert "Sign Out" in html_details
    # Verify sidebar and navigation items are excluded on quick-details
    assert 'id="portal-sidebar"' not in html_details
    assert 'href="/patient/record"' not in html_details
    assert 'href="/patient/reminders"' not in html_details
    assert 'href="/patient/health-card"' not in html_details
    assert 'href="/patient/profile"' not in html_details


def test_dedicated_login_pages_render(client):
    """Req 5: Verify separate login endpoints for patient, doctor, and admin."""
    res_chooser = client.get("/signin")
    assert res_chooser.status_code == 200
    assert "Select Your Portal" in res_chooser.data.decode("utf-8")

    res_patient = client.get("/signin/patient")
    assert res_patient.status_code == 200
    assert "Patient Portal Login" in res_patient.data.decode("utf-8")

    res_doctor = client.get("/signin/doctor")
    assert res_doctor.status_code == 200
    assert "Doctor Portal Login" in res_doctor.data.decode("utf-8")

    res_admin = client.get("/signin/admin")
    assert res_admin.status_code == 200
    assert "Admin Authentication" in res_admin.data.decode("utf-8")


def test_patient_cannot_access_doctor_or_admin_portal(client, create_user):
    """Req 6: Cross-portal isolation. Patient attempting to access doctor or admin is blocked and redirected."""
    username = "pat_security_test"
    pin = "123456"
    uid = create_user(username=username, role="patient", pin=pin)

    # Sign in as patient
    res = client.post("/api/v1/auth/signin/pin", json={"user_id": uid, "pin": pin, "portal": "patient"})
    assert res.status_code == 200

    # 1. Patient opens patient dashboard -> 200 OK
    p_page = client.get("/patient/")
    assert p_page.status_code == 200
    assert "Patient Portal" in p_page.data.decode("utf-8")

    # 2. Patient tries to open doctor dashboard -> Denied / Redirected
    d_page = client.get("/doctor/")
    assert d_page.status_code == 302
    assert "/patient/" in d_page.headers.get("Location", "")

    # 3. Patient tries to open admin dashboard -> Denied / Redirected
    a_page = client.get("/admin/")
    assert a_page.status_code == 302
    assert "/patient/" in a_page.headers.get("Location", "")


def test_unapproved_doctor_cannot_access_doctor_portal(client, create_user):
    """Req 6: Doctor pending admin approval cannot access clinical portal."""
    username = "doc_pending_test"
    pin = "123456"
    uid = create_user(username=username, role="doctor", status="pending", pin=pin)

    # Direct access is blocked and redirected to waiting-approval
    # Set session
    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "doctor"
        sess["roles"] = ["doctor"]

    page = client.get("/doctor/")
    assert page.status_code == 302
    assert "/waiting-approval" in page.headers.get("Location", "")


def test_shared_sidebar_consistency_across_portal_pages(client, create_user):
    """Req 2 & 3: Sidebar component must be consistent across pages in the same portal."""
    username = "doc_sidebar_test"
    pin = "123456"
    uid = create_user(username=username, role="doctor", status="approved", pin=pin)

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "doctor"
        sess["roles"] = ["doctor"]

    # Load 3 different doctor pages
    p1 = client.get("/doctor/").data.decode("utf-8")
    p2 = client.get("/doctor/scan").data.decode("utf-8")
    p3 = client.get("/doctor/patients").data.decode("utf-8")

    # In all 3 pages, current doctor sidebar links must be present and removed items must not
    for page in (p1, p2, p3):
        assert "Doctor Portal" in page
        assert "Emergency Face Scan" in page
        assert "Patient Records" in page
        assert "Unknown Patient Cases" not in page
        assert "Correction Requests" not in page
        assert "Sign Out" in page


def test_signout_terminates_session(client, create_user):
    """Req 8: Sign-out endpoint clears session and prevents back navigation."""
    username = "signout_test"
    password = "AdminPassword10!"
    create_user(username=username, role="admin", password=password)

    client.post("/api/v1/auth/signin/admin", json={"username": username, "password": password})
    assert client.get("/admin/").status_code == 200

    # Execute logout
    res = client.get("/logout")
    assert res.status_code == 302
    assert "/signin" in res.headers.get("Location", "")

    # Protected page now redirects to login
    recheck = client.get("/admin/")
    assert recheck.status_code == 302
    assert "/signin" in recheck.headers.get("Location", "")


def test_patient_sidebar_order_and_items(client, create_user):
    """Test patient sidebar contains only the 5 required items in exact order plus Sign Out."""
    username = "pat_sidebar_order_test"
    uid = create_user(username=username, role="patient", pin="123456")

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]

    res = client.get("/patient/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    # Required items
    assert 'href="/patient/"' in html
    assert 'href="/patient/record"' in html
    assert 'href="/patient/reminders"' in html
    assert 'href="/patient/health-card"' in html
    assert 'href="/patient/profile"' in html
    assert 'Sign Out' in html

    # Excluded items
    assert 'href="/patient/access-history"' not in html
    assert 'href="/patient/privacy"' not in html

    # Excluded routes redirect to patient dashboard
    res_hist = client.get("/patient/access-history")
    assert res_hist.status_code == 302
    assert "/patient/" in res_hist.headers.get("Location", "")

    res_priv = client.get("/patient/privacy")
    assert res_priv.status_code == 302
    assert "/patient/" in res_priv.headers.get("Location", "")

    # Verify exact order
    pos_dash = html.find('href="/patient/"')
    pos_rec = html.find('href="/patient/record"')
    pos_rem = html.find('href="/patient/reminders"')
    pos_card = html.find('href="/patient/health-card"')
    pos_prof = html.find('href="/patient/profile"')

    assert -1 < pos_dash < pos_rec < pos_rem < pos_card < pos_prof


def test_patient_dashboard_cleanliness(client, create_user):
    """Test patient dashboard displays only the emergency summary fields and no extra boxes."""
    username = "pat_dash_clean_test"
    uid = create_user(username=username, role="patient", pin="123456")

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]

    res = client.get("/patient/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    assert "Welcome," in html
    assert "Your emergency health record is active and ready to assist trauma teams." in html
    assert "BLOOD GROUP" in html
    assert "ON FILE" in html
    assert "SEVERE ALLERGIES" in html
    assert "CRITICAL CONDITIONS" in html
    assert "EMERGENCY CONTACT" in html

    # Extra containers removed
    assert "Print Emergency Card" not in html
    assert "Medications &amp; Reminders" not in html
    assert "Clinical Access Transparency" not in html
    assert "Biometric Emergency Search Active" not in html


def test_patient_record_correction_button_removed(client, create_user):
    """Test medical records page does not display Report Data Correction button."""
    username = "pat_rec_test"
    uid = create_user(username=username, role="patient", pin="123456")

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]

    res = client.get("/patient/record")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    assert "My Medical Record" in html
    assert "Report Data Correction" not in html
    assert 'id="btn-request-correction"' not in html


def test_patient_reminders_cleanliness(client, create_user):
    """Test medication reminders page has dosage removed, alarm days picker and clock present."""
    username = "pat_rem_test"
    uid = create_user(username=username, role="patient", pin="123456")

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]

    res = client.get("/patient/reminders")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    assert "Medication Reminders" in html
    assert "Dosage" not in html
    assert "dosage" not in html
    assert 'id="rem-alarm-time"' in html
    assert 'id="alarm-days-container"' in html
    assert 'class="day-pill' in html


def test_patient_healthcard_cleanliness(client, create_user):
    """Test QR emergency card has privacy notice and regenerate button removed."""
    username = "pat_card_test"
    uid = create_user(username=username, role="patient", pin="123456")

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]

    res = client.get("/patient/health-card")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    assert "Printable Emergency Wallet Card" in html
    assert "Print Card" in html
    assert "Privacy Protection:" not in html
    assert "Regenerate QR" not in html
    assert 'id="btn-regen-token"' not in html


def test_patient_profile_notice_removed(client, create_user):
    """Test that locked clinical fields notice is removed from profile page."""
    username = "pat_pro_test"
    uid = create_user(username=username, role="patient", pin="123456")

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "patient"
        sess["roles"] = ["patient"]

    res = client.get("/patient/profile")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    assert "Personal Profile Details" in html
    assert "Blood group and drug allergies are locked for patient safety" not in html
    assert "Data Correction Form" not in html


def test_doctor_dashboard_cleanliness_and_removed_pages(client, create_user):
    """Test doctor dashboard has quick actions, demo containers removed, and unknown/corrections pages removed."""
    username = "doc_clean_test"
    uid = create_user(username=username, role="doctor", status="approved", pin="123456")

    with client.session_transaction() as sess:
        sess["user_id"] = uid
        sess["active_role"] = "doctor"
        sess["roles"] = ["doctor"]

    res = client.get("/doctor/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    # Present items
    assert "Emergency Patient Face Scan" in html
    assert "Patient Directory Search" in html

    # Removed items from dashboard
    assert "Quick Actions" not in html
    assert "Emergency access rate limit: max 30 patient record opens per hour." not in html
    assert "Demo Trauma Cases" not in html
    assert "Evaluation Profiles" not in html
    assert "Ananya Sen" not in html
    assert "Rajesh Kumar" not in html
    assert "Priya Sharma" not in html

    # Unknown patient and corrections pages redirect to doctor home
    res_unknown = client.get("/doctor/unknown-patient")
    assert res_unknown.status_code == 302
    assert "/doctor/" in res_unknown.headers.get("Location", "")

    res_corr = client.get("/doctor/corrections")
    assert res_corr.status_code == 302
    assert "/doctor/" in res_corr.headers.get("Location", "")

    # Patient Directory page has live search and no static table
    res_pat_dir = client.get("/doctor/patients")
    assert res_pat_dir.status_code == 200
    html_pat_dir = res_pat_dir.data.decode("utf-8")
    assert "Patient Directory Search" in html_pat_dir
    assert "Search by patient name, phone, or Aadhaar last 4..." in html_pat_dir
    assert "Type at least 2 characters to search enrolled patients." in html_pat_dir
    assert "<table" not in html_pat_dir
    assert "Ananya Sharma" not in html_pat_dir


def test_admin_dashboard_cleanliness_and_removed_merge(admin_client):
    """Test admin dashboard removes edge ai engine status, quick links, pending approvals, and merge page."""
    res = admin_client.get("/admin/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    # Present items
    assert "Administration Dashboard" in html
    assert "Enrolled Patients" in html
    assert "Approved Doctors" in html
    assert "Audit Log Entries" in html

    # Removed items from Admin Dashboard
    assert "Pending Approvals" not in html
    assert "stat-pending" not in html
    assert "Edge AI Engine Status" not in html
    assert "Face Detector:" not in html
    assert "YuNet 2023mar (ONNX)" not in html
    assert "Face Recognizer:" not in html
    assert "SFace 2021dec (ONNX)" not in html
    assert "In-Memory Gallery:" not in html
    assert "Loaded in RAM" not in html
    assert "Biometric Encryption:" not in html
    assert "Fernet AES-128 (At Rest)" not in html
    assert "Quick Management Links" not in html
    assert "Administrator role strictly isolated: Admins cannot view clinical notes or blood types." not in html

    # Identity Merge Requests removed from nav bar
    assert "Identity Merge Requests" not in html
    assert 'href="/admin/merge"' not in html

    # Navigating to /admin/merge redirects to /admin/
    res_merge = admin_client.get("/admin/merge")
    assert res_merge.status_code == 302
    assert "/admin/" in res_merge.headers.get("Location", "")


def test_doctor_patient_emergency_and_checkup_views(doctor_client, create_user):
    """Test dedicated Emergency Trauma (Read-Only) and Personal Checkup (Editable) pages."""
    pid = create_user(username="pat_dual_test", role="patient")

    # 1. Open record without verification_type specified -> defaults cleanly to verified
    open_res = doctor_client.post("/api/v1/clinical/open-record", json={
        "patient_id": pid,
        "confidence": 0.75,
        "method": "er_scan"
    })
    assert open_res.status_code == 200
    res_json = open_res.get_json()
    assert res_json["ok"] is True
    assert res_json["data"]["verification_type"] == "verified"
    assert res_json["data"]["is_read_only"] is False

    # 2. Emergency Trauma Bay (Read-Only) view renders
    res_emerg = doctor_client.get(f"/doctor/patient/{pid}/emergency")
    assert res_emerg.status_code == 200
    html_emerg = res_emerg.data.decode("utf-8")
    assert "Emergency Trauma Bay — Read-Only Mode" in html_emerg
    assert "Switch to Personal Checkup (Edit &amp; Update)" in html_emerg or "Switch to Personal Checkup" in html_emerg
    assert "Critical Emergency Profile (Read-Only)" in html_emerg
    assert "BLOOD GROUP" in html_emerg

    # 3. Personal Checkup (Editable) view renders
    res_check = doctor_client.get(f"/doctor/patient/{pid}/checkup")
    assert res_check.status_code == 200
    html_check = res_check.data.decode("utf-8")
    assert "Personal Checkup &amp; Clinical Consultation — Edit Mode" in html_check or "Personal Checkup" in html_check
    assert "View Emergency Trauma Summary (Read-Only)" in html_check
    assert "form-edit-health-details" in html_check
    assert "form-add-medication" in html_check
    assert "form-consultation-entry" in html_check

    # 4. Updating critical strip works in checkup mode
    update_res = doctor_client.post(f"/api/v1/clinical/patient/{pid}/critical-strip", json={
        "blood_group": "AB+",
        "allergies": ["Sulfa", "Penicillin"],
        "conditions": ["Hypertension", "Asthma"],
        "reason": "Consultation checkup update"
    })
    assert update_res.status_code == 200
    assert update_res.get_json()["ok"] is True

    # 5. Unified 1-click consultation save (blood group, allergies, conditions, issues & medications)
    cons_res = doctor_client.post(f"/api/v1/clinical/patient/{pid}/consultation", json={
        "blood_group": "B+",
        "allergies": ["Skin Allergy", "Sulfa"],
        "conditions": ["Saridon", "Seasonal Asthma"],
        "issues": "Patient presents with headache and sore throat.",
        "medications": "Dolo 650mg - twice daily for 5 days\nCetrizine 10mg - once at night for 3 days",
        "vitals": {"bp": "120/80", "pulse": "74", "spo2": "99", "temp": "98.6"}
    })
    assert cons_res.status_code == 200
    cons_data = cons_res.get_json()
    assert cons_data["ok"] is True
    assert cons_data["data"]["medications_added"] == 2




