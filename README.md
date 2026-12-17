# FACE2CARE — Biometric Emergency Health Record System

> **Decision-support tool only. Always verify patient identity before clinical treatment.**

FACE2CARE is an edge-first, on-premise emergency health record and biometric profile retrieval system built for acute trauma and emergency care. Authorized emergency doctors can scan an unidentified or unconscious patient's face via webcam or mobile camera to retrieve a critical **Emergency Summary** (blood group, drug allergies, chronic conditions, implants, active medications, and next-of-kin contacts) with strict role-based access control and tamper-evident audit logging.

---

## Features

### 1. Biometric Face Recognition & Liveness Pipeline
- **Multi-Pass Face Detection (`YuNet`):** Uses OpenCV Zoo `face_detection_yunet_2023mar.onnx` with a 6-pass multi-scale detection strategy (`app/face/detect.py`).
- **Face Embeddings (`SFace` / optional `ArcFace`):** Uses OpenCV Zoo `face_recognition_sface_2021dec.onnx` to extract L2-normalized 128-D embeddings (`app/face/embed.py`), with optional ArcFace ONNX support (`app/face/models.py`).
- **Quality & Liveness Gates:** Checks bounding-box size, blur, and illumination (`app/face/quality.py`); performs passive 2D FFT spectral + HSV/YCrCb color dispersion anti-spoofing and optional active head-turn liveness challenges (`app/face/liveness.py`).
- **In-Memory Matching Gallery (`app/face/gallery.py`):** Evaluates real captures and enrolment augmentations separately using NumPy matrix dot products and categorizes results into **Strong Match** (`>= 0.58`), **Possible Match** (`>= 0.45`), **Ambiguous** (top two candidates within `0.05`), or **No Match**.

### 2. Three Isolated Portals
- **Patient Portal (`/patient/*`):**
  - 3-step self-registration with 5-pose face enrolment and explicit biometric consent (`/register`).
  - Face sign-in (`/patient/face-signin`) or username/phone + 6-digit PIN sign-in (`/signin/patient`).
  - Manage profile, emergency contacts, medication reminders, biometric consent, and view access audit history.
  - Printable **Public QR Emergency Health Card** (`/c/<token>`) exposing **only 4 fields**: name, blood group, allergies, and primary emergency contact.
- **Doctor Portal (`/doctor/*`):**
  - Registration requires administrator verification and approval before clinical access is granted.
  - **Trauma Bay ER Scan (`/doctor/scan`):** Live camera or image upload 1:N patient lookup (rate-limited to 30 scans/hour by default).
  - **Directory Search & Emergency Override:** Search by name, phone, patient code, or Aadhaar last 4 digits; opening an unverified record requires an explicit reason and enforces a read-only emergency view.
  - **Versioned Clinical Charting:** Append-only `medical_entries` (`diagnosis`, `surgery`, `history`, `note`, `vital`) and `medications` management.
  - Supports **dual-role** accounts (Doctor + Patient) under one user with role switching.
- **Admin Console (`/admin/*`):**
  - Password-authenticated administrator portal (`/signin/admin`).
  - Doctor approval/rejection queue, system statistics, immutable audit log viewer and CSV export, threshold/timeout settings, database backup export (`.xlsx` or `.db`), and demo-mode safe reset.
  - Strict privacy boundary: administrators cannot view patient medical records or patient face thumbnails.

### 3. Security & Privacy Architecture
- **Encrypted Biometrics at Rest:** Face embeddings and centroids are encrypted with `Fernet` (AES-128-CBC + HMAC) before storage in SQLite (`app/security/crypto.py`).
- **Aadhaar Privacy:** Full Aadhaar numbers are never stored; only a salted `HMAC-SHA256` hash (`AADHAAR_PEPPER`) and the last 4 digits are persisted.
- **Tamper-Evident Audit Log:** SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers (`app/db/schema.sql`) enforce strict append-only logging on `audit_log`.
- **Web Hardening:** `HttpOnly` + `SameSite=Lax` session cookies, 15-minute inactivity timeout, CSRF protection (`app/security/csrf.py`), IP & account lockout rate limiting (`app/security/ratelimit.py`), `X-Frame-Options: DENY`, `Content-Security-Policy`, and `Cache-Control: no-store` on all clinical/API routes.

---

## Quick Start

### Prerequisites
- Python 3.10+ (tested on Python 3.14)
- `pip`

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Application
```bash
python app.py
```
On first startup, `app.py` automatically:
1. Generates `.env` with fresh cryptographic keys (`SECRET_KEY`, `AADHAAR_PEPPER`, `FERNET_KEY`) if not already present.
2. Downloads the OpenCV Zoo ONNX models (`face_detection_yunet_2023mar.onnx` and `face_recognition_sface_2021dec.onnx`) into `models/` if missing.
3. Initializes the SQLite database (`data/face2care.db`) in WAL mode with foreign keys and audit triggers.
4. Provisions an initial Administrator account if none exists (`admin` / `admin123` — change this immediately for any non-local deployment).
5. Starts the Waitress WSGI server at `http://localhost:5000`.

### 3. Mobile Camera Testing (LAN HTTPS)
Browsers require HTTPS for `getUserMedia` camera access over a local network. Launch with:
```bash
python app.py --https
```
This generates a self-signed certificate in `data/server.crt` and `data/server.key` and prints the LAN URL (e.g., `https://<your-lan-ip>:5000`).

---

## Configuration

Copy `.env.example` to `.env` if you want to supply your own keys before running `python app.py`:

| Variable | Description | Default |
| :--- | :--- | :--- |
| `SECRET_KEY` | Flask session signing key | Auto-generated hex |
| `AADHAAR_PEPPER` | Secret pepper for Aadhaar HMAC-SHA256 | Auto-generated hex |
| `FERNET_KEY` | Fernet key for encrypting face templates | Auto-generated key |
| `DATABASE_PATH` | SQLite database path | `data/face2care.db` |
| `THUMBS_DIR` | Directory for 160×160 face thumbnails | `data/thumbs` |
| `MODELS_DIR` | Directory for ONNX face models | `models` |

---

## Project Structure

```text
.
├── app.py                      # Single-command launcher (env, models, DB init, Waitress/HTTPS)
├── requirements.txt            # Pinned Python dependencies
├── .env.example                # Environment variable template
├── .gitignore                  # Excludes DBs, .env, backups, ONNX models, caches
├── app/
│   ├── __init__.py             # Flask app factory, security headers, /thumbs/<filename>
│   ├── config.py               # Thresholds, rate limits, and directory configuration
│   ├── api/                    # REST API v1 blueprints
│   │   ├── auth.py             # Registration, face/PIN/password login, role switching
│   │   ├── face.py             # Live quality check and ER 1:N face scan
│   │   ├── clinical.py         # Directory search, record open/override, clinical entries
│   │   ├── patient.py          # Patient profile, reminders, consent, QR card, audit view
│   │   ├── admin.py            # Doctor approvals, stats, audit export, settings, backups
│   │   └── public.py           # Unauthenticated 4-field public QR emergency card API
│   ├── db/                     # SQLite WAL connection and repository modules
│   │   ├── schema.sql          # Tables, indexes, default settings, append-only triggers
│   │   ├── connection.py       # Connection lifecycle and schema initialization
│   │   ├── users.py            # Users, roles, and doctor verification details
│   │   ├── patients.py         # Patient profiles and directory search
│   │   ├── entries.py          # Versioned medical entries, meds, reminders, QR cards
│   │   ├── faces.py            # Encrypted face template storage
│   │   ├── audit.py            # Append-only audit log writer and queries
│   │   └── settings.py         # Runtime threshold and toggle settings
│   ├── face/                   # Computer vision & biometric matching engine
│   │   ├── models.py           # YuNet, SFace, and optional ArcFace ONNX loader
│   │   ├── detect.py           # 6-pass multi-scale face detector
│   │   ├── quality.py          # Box size, blur, brightness, and pose gates
│   │   ├── embed.py            # 128-D embedding extraction and centroid calculation
│   │   ├── augment.py          # Enrolment augmentations (stored separately from real)
│   │   ├── liveness.py         # Passive 2D FFT + color dispersion & active head-turn
│   │   └── gallery.py          # In-memory NumPy cosine similarity matching gallery
│   ├── pages/                  # Server-rendered HTML shell routes
│   ├── security/               # Auth, crypto, CSRF, permissions, and rate limiting
│   ├── static/                 # CSS design system, vanilla ES modules, SVG assets
│   └── templates/              # Jinja2 templates for Public, Patient, Doctor, and Admin views
├── backups/                    # Database backup directory (ignored by git)
├── data/                       # Runtime SQLite DB and thumbnails (ignored by git)
├── models/                     # ONNX model directory (auto-downloaded on startup)
├── tests/                      # Pytest unit and integration test suite
└── tools/                      # UI/DOM baseline contract metadata
```

---

## Running Automated Tests

Run the full test suite (uses an isolated temporary database and cleans up automatically):

```bash
pytest -v
```

Test coverage includes authentication, lockouts, role-based access control, clinical override rules, rate limiting, database immutability triggers, Aadhaar non-storage, biometric matching/ambiguity rules, and UI/portal isolation flows.

---

## GitHub Deployment Notes

- All runtime records, SQLite databases (`data/*.db`), thumbnails (`data/thumbs/`), backups (`backups/*`), local `.env` secrets, and downloaded `.onnx` model binaries are excluded via `.gitignore`.
- New clones start completely clean and bootstrap `.env`, `models/`, and `data/face2care.db` automatically when running `python app.py`.
