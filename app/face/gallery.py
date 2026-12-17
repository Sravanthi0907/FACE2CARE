"""
In-memory face gallery for fast 1:N emergency matching (Sections 7.6, 7.7, 7.8).

Key principles:
- NumPy matrix dot product (sub-millisecond matching).
- Real embeddings and augmented embeddings evaluated separately.
- Real score = max(real captures, centroid).
- Augmented score can only lift 'No match' to 'Possible' and sets low_reliability;
  NEVER creates 'Strong match'.
- Low reliability / Haar detection caps result at 'Possible'.
- Ambiguity rule: top two DIFFERENT people both >= possible_threshold and within 0.05
  of each other flags 'Ambiguous'.
- Only searches users with consent_active = 1 AND emergency_id_allowed = 1.
"""
import logging
import threading
import numpy as np

from app import config as cfg

logger = logging.getLogger(__name__)

_lock = threading.RLock()

# In-memory matrix caches
_real_matrix = None         # np.ndarray shape (N_real, 128)
_real_user_ids = None       # np.ndarray shape (N_real,)
_aug_matrix = None          # np.ndarray shape (N_aug, 128)
_aug_user_ids = None        # np.ndarray shape (N_aug,)
_user_metadata = {}         # user_id -> dict(full_name, dob, gender, thumb_file, patient_code)
_loaded = False


def load_gallery():
    """
    Decrypt all active face templates from database into memory.
    Called at app startup and whenever templates change.
    """
    global _real_matrix, _real_user_ids, _aug_matrix, _aug_user_ids, _user_metadata, _loaded
    with _lock:
        try:
            from app.db import faces as face_repo, connection as db_conn
            from app.security.crypto import decrypt_embeddings

            # Query all searchable patient templates with user metadata
            sql = """
                SELECT f.user_id, f.embeddings_enc, f.augmented_enc, f.centroid_enc,
                       f.thumb_file, f.is_temporary,
                       u.full_name, u.dob, u.gender,
                       p.patient_code
                FROM face_templates f
                JOIN users u ON u.id = f.user_id
                JOIN patient_profiles p ON p.user_id = f.user_id
                WHERE f.consent_active = 1
                  AND p.emergency_id_allowed = 1
                  AND u.status IN ('approved', 'pending')
            """
            rows = db_conn.fetchall(sql)

            real_rows = []
            real_ids = []
            aug_rows = []
            aug_ids = []
            metadata = {}

            for r in rows:
                uid = r["user_id"]
                metadata[uid] = {
                    "user_id": uid,
                    "full_name": r["full_name"],
                    "dob": r["dob"],
                    "gender": r["gender"],
                    "thumb_file": r["thumb_file"],
                    "patient_code": r["patient_code"] or "",
                    "is_temporary": bool(r["is_temporary"]),
                }

                # Decrypt real embeddings
                try:
                    reals = decrypt_embeddings(r["embeddings_enc"])
                    for vec in reals:
                        real_rows.append(vec)
                        real_ids.append(uid)
                except Exception as e:
                    logger.warning("Failed to decrypt real embeddings for user %s: %s", uid, e)

                # Decrypt centroid
                try:
                    centroid = decrypt_embeddings(r["centroid_enc"])
                    real_rows.append(centroid)
                    real_ids.append(uid)
                except Exception as e:
                    logger.warning("Failed to decrypt centroid for user %s: %s", uid, e)

                # Decrypt augmented embeddings (if present)
                if r["augmented_enc"]:
                    try:
                        augs = decrypt_embeddings(r["augmented_enc"])
                        for vec in augs:
                            aug_rows.append(vec)
                            aug_ids.append(uid)
                    except Exception as e:
                        logger.warning("Failed to decrypt augmented embeddings for user %s: %s", uid, e)

            dim = 128
            if real_rows:
                dim = len(real_rows[0])
                _real_matrix = np.array(real_rows, dtype=np.float32)
                _real_user_ids = np.array(real_ids, dtype=np.int32)
            else:
                _real_matrix = np.empty((0, dim), dtype=np.float32)
                _real_user_ids = np.empty((0,), dtype=np.int32)

            if aug_rows:
                dim = len(aug_rows[0])
                _aug_matrix = np.array(aug_rows, dtype=np.float32)
                _aug_user_ids = np.array(aug_ids, dtype=np.int32)
            else:
                _aug_matrix = np.empty((0, dim), dtype=np.float32)
                _aug_user_ids = np.empty((0,), dtype=np.int32)

            _user_metadata = metadata
            _loaded = True
            logger.info("Face gallery loaded: %d searchable users (%d real, %d aug vectors).",
                        len(metadata), len(real_rows), len(aug_rows))
        except Exception as exc:
            logger.error("Failed to load face gallery: %s", exc)


def is_loaded() -> bool:
    return _loaded


def match_1to1(probe_vec: np.ndarray, user_id: int) -> dict:
    """
    1:1 verification for login against THAT account only.
    Thresholds:
    - score >= 0.45: PASS
    - 0.363 <= score < 0.45: RETRY
    - score < 0.363: FAIL
    """
    from app.db import faces as face_repo, settings as settings_repo
    from app.security.crypto import decrypt_embeddings

    pass_th = settings_repo.get_float("login_pass_threshold", cfg.LOGIN_PASS_THRESHOLD)
    retry_th = settings_repo.get_float("login_retry_threshold", cfg.LOGIN_RETRY_THRESHOLD)

    template = face_repo.get_template(user_id)
    if not template or not template["consent_active"]:
        return {"status": "FAIL", "score": 0.0, "reason": "No face template registered."}

    try:
        reals = decrypt_embeddings(template["embeddings_enc"])
        centroid = decrypt_embeddings(template["centroid_enc"])
        all_vecs = reals + [centroid]
    except Exception as e:
        logger.error("Failed to decrypt template for 1:1: %s", e)
        return {"status": "FAIL", "score": 0.0, "reason": "Template decryption error."}

    probe = np.asarray(probe_vec, dtype=np.float32).flatten()
    mat = np.array(all_vecs, dtype=np.float32)
    scores = np.dot(mat, probe)
    max_score = float(np.max(scores))

    if max_score >= pass_th:
        return {"status": "PASS", "score": round(max_score, 3)}
    elif max_score >= retry_th:
        return {"status": "RETRY", "score": round(max_score, 3), "hint": "Please try again, look directly at camera"}
    else:
        return {"status": "FAIL", "score": round(max_score, 3), "hint": "Face did not match account"}


def check_duplicate_face(probe_vec: np.ndarray) -> list[dict]:
    """
    Check if probe face matches any existing registered user with score >= 0.55.
    Used during registration to trigger dual-role or duplicate detection.
    """
    from app.db import settings as settings_repo
    dual_th = settings_repo.get_float("dual_role_threshold", cfg.DUAL_ROLE_THRESHOLD)

    with _lock:
        if _real_matrix is None or len(_real_matrix) == 0:
            return []

        probe = np.asarray(probe_vec, dtype=np.float32).flatten()
        sims = np.dot(_real_matrix, probe)

        user_scores = {}
        for uid, sim in zip(_real_user_ids, sims):
            if uid not in user_scores or sim > user_scores[uid]:
                user_scores[uid] = float(sim)

        matches = []
        for uid, score in user_scores.items():
            if score >= dual_th:
                matches.append({"user_id": int(uid), "score": round(score, 3)})

        matches.sort(key=lambda m: m["score"], reverse=True)
        return matches


def search_1toN(probe_vec: np.ndarray, quality_flag: str = "normal", is_haar: bool = False) -> list[dict]:
    """
    1:N ER Emergency Scan matching against the in-memory gallery.
    Returns up to 3 candidate dicts with:
      user_id, patient_code, full_name, dob, gender, thumb_file,
      confidence (0..100%), score, status, quality_flag, warning
    """
    from app.db import settings as settings_repo

    strong_th = settings_repo.get_float("strong_threshold", cfg.STRONG_THRESHOLD)
    possible_th = settings_repo.get_float("possible_threshold", cfg.POSSIBLE_THRESHOLD)
    gap_th = settings_repo.get_float("ambiguity_gap", cfg.AMBIGUITY_GAP)

    with _lock:
        if _real_matrix is None or len(_real_matrix) == 0:
            return []

        probe = np.asarray(probe_vec, dtype=np.float32).flatten()

        # Step 1: Real matrix dot product
        real_sims = np.dot(_real_matrix, probe)
        user_real_scores = {}
        for uid, sim in zip(_real_user_ids, real_sims):
            if uid not in user_real_scores or sim > user_real_scores[uid]:
                user_real_scores[uid] = float(sim)

        # Step 2: Aug matrix dot product
        user_aug_scores = {}
        if _aug_matrix is not None and len(_aug_matrix) > 0:
            aug_sims = np.dot(_aug_matrix, probe)
            for uid, sim in zip(_aug_user_ids, aug_sims):
                if uid not in user_aug_scores or sim > user_aug_scores[uid]:
                    user_aug_scores[uid] = float(sim)

        # Step 3: Evaluate candidates
        candidates = []
        is_low_reliability = (quality_flag == "low_reliability") or is_haar

        for uid, meta in _user_metadata.items():
            real_score = user_real_scores.get(uid, -1.0)
            aug_score = user_aug_scores.get(uid, -1.0)

            final_score = real_score
            user_low_rel = is_low_reliability

            # Augmented score rule: only lifts No Match to Possible
            if real_score < possible_th and aug_score >= possible_th:
                final_score = aug_score
                user_low_rel = True

            # Determine match status
            if final_score >= strong_th:
                # Strong match unless low reliability or Haar
                if user_low_rel or is_haar:
                    status = "Possible match"
                else:
                    status = "Strong match"
            elif final_score >= possible_th:
                status = "Possible match"
            else:
                status = "No match"

            if final_score >= 0.20:  # Candidate filtering floor
                candidates.append({
                    "user_id": uid,
                    "patient_code": meta["patient_code"],
                    "full_name": meta["full_name"],
                    "dob": meta["dob"],
                    "gender": meta["gender"],
                    "thumb_file": meta["thumb_file"],
                    "is_temporary": meta["is_temporary"],
                    "score": round(final_score, 3),
                    "confidence": max(0, min(100, int(round(final_score * 100)))),
                    "status": status,
                    "low_reliability": user_low_rel,
                    "is_haar": is_haar,
                })

        # Sort highest score first
        candidates.sort(key=lambda c: c["score"], reverse=True)

        # Deduplicate candidates by user_id so no user appears twice
        unique_candidates = []
        seen_uids = set()
        for c in candidates:
            uid = c["user_id"]
            if uid in seen_uids:
                continue
            seen_uids.add(uid)
            unique_candidates.append(c)

        top = unique_candidates[:cfg.SCAN_RESULT_MAX]

        # Step 4: Ambiguity detection
        # If top two DIFFERENT people both >= possible_th and within ambiguity gap
        if len(top) >= 2:
            first, second = top[0], top[1]
            if first["score"] >= possible_th and second["score"] >= possible_th:
                if abs(first["score"] - second["score"]) <= gap_th:
                    first["status"] = "Ambiguous"
                    second["status"] = "Ambiguous"
                    first["is_ambiguous"] = True
                    second["is_ambiguous"] = True

        return top
