"""
Face template repository.

Template fields:
- user_id (unique)
- embeddings_enc: Fernet-encrypted JSON of real captures (list of 128-d lists)
- augmented_enc: Fernet-encrypted JSON of augmented captures (SEPARATE from real)
- centroid_enc: Fernet-encrypted JSON of centroid vector (128-d list)
- thumb_file: filename of 160x160 JPEG stored in data/thumbs/ (e.g. u12_thumb.jpg)
- consent_active: 0 or 1
- consent_at: timestamp
- is_temporary: 1 for Unknown Patients, 0 for regular users
- enrolled_at: timestamp
"""
from . import connection as db


def upsert_template(user_id: int, embeddings_enc: str, centroid_enc: str,
                    thumb_file: str, augmented_enc: str = None,
                    consent_active: int = 1, is_temporary: int = 0):
    """Store or update face template."""
    db.execute(
        """
        INSERT INTO face_templates (
            user_id, embeddings_enc, augmented_enc, centroid_enc,
            thumb_file, consent_active, is_temporary, enrolled_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(user_id) DO UPDATE SET
            embeddings_enc = excluded.embeddings_enc,
            augmented_enc = excluded.augmented_enc,
            centroid_enc = excluded.centroid_enc,
            thumb_file = excluded.thumb_file,
            consent_active = excluded.consent_active,
            is_temporary = excluded.is_temporary,
            enrolled_at = datetime('now')
        """,
        (user_id, embeddings_enc, augmented_enc, centroid_enc,
         thumb_file, consent_active, is_temporary)
    )
    db.commit()


def get_template(user_id: int):
    """Fetch face template for user."""
    return db.fetchone("SELECT * FROM face_templates WHERE user_id = ?", (user_id,))


def get_all_searchable_templates():
    """
    Return all active templates that have consent_active = 1
    AND emergency_id_allowed = 1 for 1:N emergency scan gallery matching.
    """
    return db.fetchall(
        """
        SELECT f.user_id, f.embeddings_enc, f.augmented_enc, f.centroid_enc,
               f.thumb_file, f.is_temporary
        FROM face_templates f
        LEFT JOIN patient_profiles p ON p.user_id = f.user_id
        WHERE f.consent_active = 1
          AND (p.emergency_id_allowed IS NULL OR p.emergency_id_allowed = 1)
        """
    )


def get_all_active_templates():
    """Return all templates where consent_active = 1 (including dual-role/doctors)."""
    return db.fetchall(
        """
        SELECT user_id, embeddings_enc, augmented_enc, centroid_enc,
               thumb_file, is_temporary
        FROM face_templates
        WHERE consent_active = 1
        """
    )


def set_consent(user_id: int, consent_active: bool):
    """Toggle consent for face emergency identification."""
    db.execute(
        """
        UPDATE face_templates
        SET consent_active = ?, consent_at = datetime('now')
        WHERE user_id = ?
        """,
        (1 if consent_active else 0, user_id)
    )
    db.commit()


def delete_template(user_id: int):
    """Permanently delete face template and thumbnail reference."""
    db.execute("DELETE FROM face_templates WHERE user_id = ?", (user_id,))
    db.commit()


def get_thumb_file(user_id: int) -> str | None:
    """Return filename of thumbnail in data/thumbs/."""
    row = db.fetchone("SELECT thumb_file FROM face_templates WHERE user_id = ?", (user_id,))
    return row["thumb_file"] if row else None
