-- ============================================================================
-- FACE2CARE DATABASE SCHEMA
-- SQLite 3 with WAL mode, foreign keys, strict triggers, and append-only audit
-- ============================================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- ----------------------------------------------------------------------------
-- Schema Version
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_version (
    version    INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- Users: Patients, Doctors, Admin
-- Notice: password_hash is ADMIN ONLY (null for patient/doctor).
-- Patients & doctors use live face recognition with 6-digit pin_hash as fallback.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL UNIQUE,       -- lowercase
    full_name       TEXT NOT NULL,
    phone           TEXT,                       -- 10 digits
    dob             TEXT,                       -- YYYY-MM-DD
    gender          TEXT,                       -- M, F, O, U
    aadhaar_hash    TEXT,                       -- HMAC-SHA256 with pepper
    aadhaar_last4   TEXT,                       -- Exactly last 4 digits
    pin_hash        TEXT,                       -- Werkzeug hash of 6-digit PIN
    password_hash   TEXT,                       -- ADMIN ONLY, NULL for others
    status          TEXT NOT NULL DEFAULT 'approved' CHECK(status IN ('pending', 'approved', 'rejected', 'suspended')),
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,                       -- ISO timestamp if locked
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_status ON users(status);

-- ----------------------------------------------------------------------------
-- User Roles: Supports dual-role (Doctor + Patient) under ONE user account
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_roles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK(role IN ('patient', 'doctor', 'admin')),
    UNIQUE(user_id, role)
);

CREATE INDEX IF NOT EXISTS idx_user_roles_user ON user_roles(user_id);
CREATE INDEX IF NOT EXISTS idx_user_roles_role ON user_roles(role);

-- ----------------------------------------------------------------------------
-- Doctor Details: Verification and Approval
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS doctor_details (
    user_id         INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    licence_no      TEXT NOT NULL,
    hospital        TEXT NOT NULL,
    department      TEXT NOT NULL,
    approved_by     INTEGER REFERENCES users(id),
    approved_at     TEXT,
    reject_reason   TEXT,
    is_dual_role    INTEGER NOT NULL DEFAULT 0 CHECK(is_dual_role IN (0, 1))
);

-- ----------------------------------------------------------------------------
-- Face Templates: Encrypted at rest with Fernet
-- Real embeddings and augmented embeddings are kept STRICTLY SEPARATE.
-- Centroid is the re-normalised mean vector of real captures.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS face_templates (
    user_id         INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    embeddings_enc  TEXT NOT NULL,              -- Fernet-encrypted JSON list of real-capture 128-d vectors
    augmented_enc   TEXT,                       -- Fernet-encrypted JSON of augmented 128-d vectors (SEPARATE)
    centroid_enc    TEXT NOT NULL,              -- Fernet-encrypted JSON of centroid 128-d vector
    thumb_file      TEXT NOT NULL,              -- Filename inside data/thumbs/ (e.g. u12_thumb.jpg)
    consent_active  INTEGER NOT NULL DEFAULT 1 CHECK(consent_active IN (0, 1)),
    consent_at      TEXT NOT NULL DEFAULT (datetime('now')),
    is_temporary    INTEGER NOT NULL DEFAULT 0 CHECK(is_temporary IN (0, 1)),
    enrolled_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- Patient Profiles: Medical emergency info & patient metadata
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS patient_profiles (
    user_id                 INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    patient_code            TEXT NOT NULL UNIQUE,       -- F2C-NNNNNN
    blood_group             TEXT,                       -- A+, A-, B+, B-, AB+, AB-, O+, O-
    allergies_json          TEXT NOT NULL DEFAULT '[]', -- JSON array of allergy tags
    conditions_json         TEXT NOT NULL DEFAULT '[]', -- JSON array of chronic conditions
    implants_json           TEXT NOT NULL DEFAULT '[]', -- JSON array of implants (e.g. pacemaker)
    emergency_contacts_json TEXT NOT NULL DEFAULT '[]', -- JSON array: [{name, relation, phone}]
    insurance_no            TEXT,
    address                 TEXT,
    language                TEXT NOT NULL DEFAULT 'en',
    emergency_id_allowed    INTEGER NOT NULL DEFAULT 1 CHECK(emergency_id_allowed IN (0, 1)),
    is_unknown              INTEGER NOT NULL DEFAULT 0 CHECK(is_unknown IN (0, 1)),
    unknown_label           TEXT                        -- e.g. "Unknown-20261112-01" or "DEMO"
);

CREATE INDEX IF NOT EXISTS idx_patient_profiles_code ON patient_profiles(patient_code);
CREATE INDEX IF NOT EXISTS idx_patient_profiles_unknown ON patient_profiles(is_unknown);

-- ----------------------------------------------------------------------------
-- Medical Entries: Versioned, append-only clinical history
-- Edits NEVER overwrite; they insert a new row with incremented version.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS medical_entries (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id          INTEGER NOT NULL REFERENCES patient_profiles(user_id) ON DELETE CASCADE,
    entry_type          TEXT NOT NULL CHECK(entry_type IN ('diagnosis', 'surgery', 'history', 'note', 'vital')),
    content_json        TEXT NOT NULL,          -- JSON dict with clinical fields
    author_id           INTEGER NOT NULL REFERENCES users(id),
    version             INTEGER NOT NULL DEFAULT 1,
    previous_version_id INTEGER REFERENCES medical_entries(id),
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_medical_entries_patient ON medical_entries(patient_id);
CREATE INDEX IF NOT EXISTS idx_medical_entries_type ON medical_entries(entry_type);

-- ----------------------------------------------------------------------------
-- Medications: Active and historical prescriptions
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS medications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id      INTEGER NOT NULL REFERENCES patient_profiles(user_id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    dose            TEXT,
    frequency       TEXT,
    instructions    TEXT,
    start_date      TEXT,                       -- YYYY-MM-DD
    end_date        TEXT,                       -- YYYY-MM-DD
    prescribed_by   INTEGER NOT NULL REFERENCES users(id),
    active          INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_medications_patient ON medications(patient_id);
CREATE INDEX IF NOT EXISTS idx_medications_active ON medications(active);

-- ----------------------------------------------------------------------------
-- Reminders: Patient dosage/medication alerts
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reminders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id      INTEGER NOT NULL REFERENCES patient_profiles(user_id) ON DELETE CASCADE,
    medicine        TEXT NOT NULL,
    dose            TEXT,
    times_json      TEXT NOT NULL DEFAULT '[]', -- JSON array of HH:MM times
    days_json       TEXT NOT NULL DEFAULT '[]', -- JSON array of days (Mon..Sun)
    active          INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_reminders_patient ON reminders(patient_id);

-- ----------------------------------------------------------------------------
-- Correction Requests: Patient requests corrections on inaccurate clinical data
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS correction_requests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id      INTEGER NOT NULL REFERENCES patient_profiles(user_id) ON DELETE CASCADE,
    field_name      TEXT NOT NULL,              -- blood_group, allergy, medicine, condition, other
    requested_text  TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'resolved', 'declined')),
    handled_by      INTEGER REFERENCES users(id),
    handler_note    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_corrections_patient ON correction_requests(patient_id);
CREATE INDEX IF NOT EXISTS idx_corrections_status ON correction_requests(status);

-- ----------------------------------------------------------------------------
-- Public Cards: Printable emergency card token
-- Exposes ONLY 4 fields (name, blood group, allergies, emergency contact)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public_cards (
    patient_id      INTEGER PRIMARY KEY REFERENCES patient_profiles(user_id) ON DELETE CASCADE,
    token           TEXT NOT NULL UNIQUE,       -- Long random hex token
    enabled         INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0, 1)),
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_public_cards_token ON public_cards(token);

-- ----------------------------------------------------------------------------
-- Audit Log: Strictly Append-Only
-- Trigger prevents UPDATE and DELETE.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp       TEXT NOT NULL DEFAULT (datetime('now')),
    actor_id        INTEGER REFERENCES users(id),
    actor_role      TEXT,                       -- patient / doctor / admin / system
    action          TEXT NOT NULL,              -- er_scan, open_record, edit, etc.
    patient_id      INTEGER REFERENCES patient_profiles(user_id),
    reason          TEXT,                       -- Mandatory for clinical open
    method          TEXT CHECK(method IN ('er_scan', 'directory', 'login', 'admin', 'system')),
    confidence      REAL,                       -- Face similarity score (0.0 to 1.0)
    quality_flag    TEXT,                       -- normal, low_reliability, etc.
    details_json    TEXT,                       -- Extra contextual metadata
    ip              TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_log(actor_id);
CREATE INDEX IF NOT EXISTS idx_audit_patient ON audit_log(patient_id);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action);

-- Audit log immutable triggers:
CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is strictly append-only; updates are prohibited');
END;

CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is strictly append-only; deletions are prohibited');
END;

-- ----------------------------------------------------------------------------
-- Login Attempts: Brute-force & Lockout tracking
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS login_attempts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    identifier      TEXT NOT NULL,              -- username or IP
    ip              TEXT NOT NULL,
    timestamp       TEXT NOT NULL DEFAULT (datetime('now')),
    success         INTEGER NOT NULL DEFAULT 0 CHECK(success IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_login_attempts_ident ON login_attempts(identifier);
CREATE INDEX IF NOT EXISTS idx_login_attempts_ip ON login_attempts(ip);
CREATE INDEX IF NOT EXISTS idx_login_attempts_ts ON login_attempts(timestamp);

-- ----------------------------------------------------------------------------
-- Settings: Admin-configurable system thresholds & toggles
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS settings (
    key             TEXT PRIMARY KEY,
    value           TEXT NOT NULL
);

-- Seed Schema Version
INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (1, datetime('now'));

-- Seed Default Settings
INSERT OR IGNORE INTO settings (key, value) VALUES ('strong_threshold', '0.58');
INSERT OR IGNORE INTO settings (key, value) VALUES ('possible_threshold', '0.45');
INSERT OR IGNORE INTO settings (key, value) VALUES ('login_pass_threshold', '0.45');
INSERT OR IGNORE INTO settings (key, value) VALUES ('login_retry_threshold', '0.363');
INSERT OR IGNORE INTO settings (key, value) VALUES ('dual_role_threshold', '0.55');
INSERT OR IGNORE INTO settings (key, value) VALUES ('ambiguity_gap', '0.05');
INSERT OR IGNORE INTO settings (key, value) VALUES ('session_timeout', '900');
INSERT OR IGNORE INTO settings (key, value) VALUES ('liveness_active_enabled', '1');
INSERT OR IGNORE INTO settings (key, value) VALUES ('demo_mode', '0');
INSERT OR IGNORE INTO settings (key, value) VALUES ('scan_hourly_limit', '30');
