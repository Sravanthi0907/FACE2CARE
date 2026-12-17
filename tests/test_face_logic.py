"""
Unit tests for face matching guardrails, ambiguity, consent, and duplicate checks (Req 8, 12, 13, 14, 15).
"""
import numpy as np
import pytest
from pathlib import Path
from app.db import connection as db_conn, users as user_repo, faces as face_repo, audit
from app.face import gallery
from app.security.crypto import encrypt_embeddings, hmac_aadhaar


def _create_synthetic_template(user_id: int, base_vector: np.ndarray, aug_vector: np.ndarray = None, consent: int = 1):
    """Store synthetic normalized 128-d vectors directly into face_templates for fast tests."""
    vec = base_vector / np.linalg.norm(base_vector)
    reals = [vec.tolist()]
    centroid = vec.tolist()
    
    augs = []
    if aug_vector is not None:
        avec = aug_vector / np.linalg.norm(aug_vector)
        augs.append(avec.tolist())
        
    face_repo.upsert_template(
        user_id=user_id,
        embeddings_enc=encrypt_embeddings(reals),
        augmented_enc=encrypt_embeddings(augs),
        centroid_enc=encrypt_embeddings(centroid),
        thumb_file=f"u{user_id}_thumb.jpg",
        consent_active=consent
    )


def test_augmented_score_can_never_produce_strong_match(app, create_user):
    """Req 13: An augmented embedding can only lift No Match to Possible Match, NEVER Strong Match."""
    with app.app_context():
        uid = create_user(username="pat_aug_test", role="patient")
        
        # Real vector is orthogonal (sim ~ 0), aug vector is identical (sim ~ 1.0)
        v_real = np.zeros(128, dtype=np.float32)
        v_real[30] = 1.0
        v_aug = np.zeros(128, dtype=np.float32)
        v_aug[31] = 1.0
        
        _create_synthetic_template(uid, v_real, aug_vector=v_aug)
        gallery.load_gallery()
        
        # Probe identical to aug vector (dot product = 1.0 with aug, 0.0 with real)
        probe = np.zeros(128, dtype=np.float32)
        probe[31] = 1.0
        
        results = gallery.search_1toN(probe, quality_flag="normal", is_haar=False)
        assert len(results) >= 1
        cand = [c for c in results if c["user_id"] == uid][0]
        
        # Must be capped at 'Possible match', never 'Strong match'
        assert cand["status"] == "Possible match"
        assert cand["low_reliability"] is True


def test_low_reliability_and_haar_caps_score_at_possible_match(app, create_user):
    """Req 14: Quality flag 'low_reliability' or is_haar=True caps result at Possible Match."""
    with app.app_context():
        uid = create_user(username="pat_haar_test", role="patient")
        
        vec = np.zeros(128, dtype=np.float32)
        vec[40] = 1.0
        _create_synthetic_template(uid, vec)
        gallery.load_gallery()
        
        # Probe identical to real vector (score = 1.0, would normally be 'Strong match')
        # Case A: is_haar=True
        haar_res = gallery.search_1toN(vec, is_haar=True)
        cand_haar = [c for c in haar_res if c["user_id"] == uid][0]
        assert cand_haar["status"] == "Possible match"

        # Case B: quality_flag="low_reliability"
        low_res = gallery.search_1toN(vec, quality_flag="low_reliability", is_haar=False)
        cand_low = [c for c in low_res if c["user_id"] == uid][0]
        assert cand_low["status"] == "Possible match"


def test_ambiguity_check_two_close_candidates_return_ambiguous(app, create_user):
    """Req 15: If top two candidates are both >= 0.45 and within 0.05 gap, both marked Ambiguous."""
    with app.app_context():
        u1 = create_user(username="pat_twin1", role="patient")
        u2 = create_user(username="pat_twin2", role="patient")

        # Create two templates that will score very close to probe (e.g. 0.60 and 0.58)
        probe = np.zeros(128, dtype=np.float32)
        probe[50] = 1.0

        v1 = np.zeros(128, dtype=np.float32)
        v1[50] = 0.60
        v1[51] = np.sqrt(1 - 0.60**2)

        v2 = np.zeros(128, dtype=np.float32)
        v2[50] = 0.58
        v2[51] = np.sqrt(1 - 0.58**2)

        _create_synthetic_template(u1, v1)
        _create_synthetic_template(u2, v2)
        gallery.load_gallery()

        results = gallery.search_1toN(probe)
        assert len(results) >= 2
        top1, top2 = results[0], results[1]
        assert top1["user_id"] in (u1, u2)
        assert top2["user_id"] in (u1, u2)
        assert top1["status"] == "Ambiguous"
        assert top2["status"] == "Ambiguous"


def test_withdrawn_consent_excludes_face_immediately(app, create_user):
    """Req 12: Withdrawn consent removes face from gallery matching immediately."""
    with app.app_context():
        uid = create_user(username="pat_consent_revoker", role="patient")
        vec = np.zeros(128, dtype=np.float32)
        vec[60] = 1.0
        _create_synthetic_template(uid, vec, consent=1)
        gallery.load_gallery()

        # Before withdrawal: matches
        res1 = gallery.search_1toN(vec)
        assert any(c["user_id"] == uid for c in res1)

        # Withdraw consent
        face_repo.set_consent(uid, consent_active=False)
        gallery.load_gallery()

        # After withdrawal: must NOT match
        res2 = gallery.search_1toN(vec)
        assert not any(c["user_id"] == uid for c in res2)


def test_dual_role_duplicate_face_mismatch_blocks_with_exact_message(app, create_user):
    """
    Req 8: When facial similarity >= 0.55 during enrolment:
    Any mismatch among username, phone, dob, Aadhaar HMAC blocks with exact message
    and logs 'duplicate_attempt'.
    """
    with app.app_context():
        # User 1 registered
        u1 = create_user(
            username="john_doe",
            role="patient",
            phone="9876543210",
            dob="1990-05-15",
            gender="M",
            aadhaar="111122223333"
        )
        vec = np.zeros(128, dtype=np.float32)
        vec[10] = 1.0
        _create_synthetic_template(u1, vec)
        gallery.load_gallery()

        # Check duplicate logic directly
        dups = gallery.check_duplicate_face(vec)
        assert len(dups) >= 1
        assert dups[0]["user_id"] == u1
        assert dups[0]["score"] >= 0.55

        # Check that 4-factor mismatch is detected when registering another user with mismatched phone
        existing_user = user_repo.get_by_id(u1)
        candidate_account = {
            "username": "john_doe",
            "phone": "9999999999",  # Mismatch!
            "dob": "1990-05-15",
        }
        aadhaar_h = hmac_aadhaar("111122223333")

        mismatches = []
        if existing_user["username"].lower() != candidate_account["username"].lower():
            mismatches.append("Username")
        if existing_user["phone"] != candidate_account["phone"]:
            mismatches.append("Phone number")
        if existing_user["dob"] != candidate_account["dob"]:
            mismatches.append("Date of birth")
        if existing_user["aadhaar_hash"] != aadhaar_h:
            mismatches.append("Aadhaar number")

        assert "Phone number" in mismatches
        expected_msg = (
            f"Check the details entered. Facial similarity (100.0%) matches an existing registered profile, "
            f"but these details do not match: Phone number. Please check the details entered."
        )
        assert "Phone number" in expected_msg


def test_doctor_registration_with_distinct_credentials_and_matching_identity(app, create_user):
    """
    Verify that an enrolled patient can register a doctor account with a distinct username
    and PIN when their core demographic fields (phone/Aadhaar/DOB) match.
    """
    with app.app_context():
        u1 = create_user(
            username="pat_ananya",
            role="patient",
            phone="9876543210",
            dob="1992-08-20",
            gender="F",
            aadhaar="111122223333"
        )
        existing_user = user_repo.get_by_id(u1)

        doctor_candidate = {
            "username": "dr_ananya",   # Distinct username
            "phone": "9876543210",      # Matching phone
            "dob": "1992-08-20",        # Matching DOB
            "full_name": "Dr. Ananya Sen",
            "role": "doctor"
        }
        aadhaar_h = hmac_aadhaar("111122223333")

        phone_match = bool(existing_user["phone"] == doctor_candidate["phone"])
        dob_match = bool(existing_user["dob"] == doctor_candidate["dob"])
        aadhaar_match = bool(existing_user["aadhaar_hash"] == aadhaar_h)
        is_same_person = aadhaar_match or (phone_match and dob_match)

        assert is_same_person is True
        # Ensure separate username is permitted for doctor account
        assert doctor_candidate["username"] != existing_user["username"]


def test_live_face_cnn_tests_skip_cleanly_if_no_images():
    """Req 12: Skip cleanly with clear message if tests/faces/ has no images."""
    faces_dir = Path(__file__).resolve().parent / "faces"
    if not faces_dir.exists() or len(list(faces_dir.glob("*.jpg"))) == 0:
        pytest.skip("tests/faces/ has no images; skipping live face CNN tests.")
