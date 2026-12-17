"""
Unit tests for database triggers, immutability, and privacy constraints (Req 10, 11).
"""
import sqlite3
import pytest
from app.db import connection as db_conn, audit, entries as entry_repo


def test_audit_log_is_append_only_triggers_prevent_update_and_delete(app, db):
    """Req 10: audit_log is append-only: direct UPDATE or DELETE raises an error."""
    with app.app_context():
        # Insert a valid log row
        log_id = audit.log(
            action="TEST_ACTION",
            actor_role="system",
            reason="Testing append-only integrity"
        )
        assert log_id is not None

        # Try direct UPDATE on audit_log
        with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError), match="strictly append-only"):
            db.execute("UPDATE audit_log SET reason = 'tampered' WHERE id = ?", (log_id,))

        # Try direct DELETE on audit_log
        with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError), match="strictly append-only"):
            db.execute("DELETE FROM audit_log WHERE id = ?", (log_id,))


def test_full_aadhaar_number_is_never_stored(db, create_user):
    """Req 11: Full 12-digit Aadhaar number is never stored in the database."""
    full_aadhaar = "998877665544"
    uid = create_user(username="aadhaar_privacy_user", aadhaar=full_aadhaar)

    # Query raw user row from database
    row = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    assert row is not None

    # Convert row to dict of string values and check no column contains full aadhaar
    row_dict = dict(row)
    for col, val in row_dict.items():
        if val is not None:
            assert full_aadhaar not in str(val), f"Full Aadhaar leaked in column '{col}'!"

    # Ensure aadhaar_last4 is exactly '5544'
    assert row_dict["aadhaar_last4"] == "5544"
    # Ensure aadhaar_hash is non-empty and not equal to plain aadhaar
    assert row_dict["aadhaar_hash"] is not None
    assert row_dict["aadhaar_hash"] != full_aadhaar


def test_medical_entries_versioning_creates_new_row(app, create_user):
    """Verifies versioned medical_entries: edits increment version and chain previous_version_id."""
    with app.app_context():
        doc_id = create_user(username="doc_writer", role="doctor")
        pat_id = create_user(username="pat_subject", role="patient")

        # Create version 1
        entry_v1_id = entry_repo.add_entry(
            patient_id=pat_id,
            entry_type="note",
            content={"title": "Initial Trauma Assessment", "notes": "Patient arrived conscious, mild abrasions."},
            author_id=doc_id
        )
        v1 = entry_repo.get_entry_by_id(entry_v1_id)
        assert v1["version"] == 1
        assert v1["previous_version_id"] is None

        # Create revision (version 2)
        entry_v2_id = entry_repo.add_entry(
            patient_id=pat_id,
            entry_type="note",
            content={"title": "Initial Trauma Assessment (Updated)", "notes": "Slight tenderness on palpation."},
            author_id=doc_id,
            previous_version_id=entry_v1_id
        )
        v2 = entry_repo.get_entry_by_id(entry_v2_id)
        assert v2["version"] == 2
        assert v2["previous_version_id"] == entry_v1_id
        assert v2["id"] != entry_v1_id

        # Ensure both rows exist in database
        entries = entry_repo.get_entries(pat_id)
        assert len(entries) == 2
