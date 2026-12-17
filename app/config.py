import os
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / os.environ.get("DATA_DIR", "data")
THUMBS_DIR = DATA_DIR / "thumbs"
MODELS_DIR = BASE_DIR / os.environ.get("MODELS_DIR", "models")
# Strip directory prefix from DATABASE_PATH env var — we always locate DB under DATA_DIR
DATABASE_PATH = DATA_DIR / os.environ.get("DATABASE_PATH", "data/face2care.db").split("/")[-1]

YUNET_MODEL = "face_detection_yunet_2023mar.onnx"
SFACE_MODEL = "face_recognition_sface_2021dec.onnx"

MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_IMAGE_DIM = 4000
THUMB_SIZE = (160, 160)
THUMB_QUALITY = 80

SESSION_TIMEOUT = 900          # 15 min inactivity
LOCKOUT_ATTEMPTS = 5
LOCKOUT_WINDOW = 300           # 5 min
LOCKOUT_DURATION = 900         # 15 min
IP_RATE_LIMIT = 20
IP_RATE_WINDOW = 600           # 10 min
SCAN_HOURLY_LIMIT = 30

# YuNet detection pass thresholds (confidence, iou, top_k, score_thresh, etc.)
YUNET_PASS_THRESHOLDS = [0.7, 0.6, 0.5, 0.35, 0.35, 0.28]
YUNET_LOW_RELIABILITY_SCORE = 0.5

# Quality gate thresholds — relaxed minimal threshold capacity for instant response
ENROL_MIN_BOX = 48
ENROL_MIN_BLUR = 10
ENROL_MIN_BRIGHTNESS = 15
ENROL_MAX_BRIGHTNESS = 245
ENROL_MIN_YUNET_SCORE = 0.35

LOGIN_MIN_BOX = 40
LOGIN_MIN_BLUR = 10
LOGIN_MIN_BRIGHTNESS = 15
LOGIN_MAX_BRIGHTNESS = 245

SCAN_MIN_BOX = 32

# Matching thresholds (also stored in settings table; these are startup defaults)
STRONG_THRESHOLD = 0.58
POSSIBLE_THRESHOLD = 0.45
LOGIN_PASS_THRESHOLD = 0.45
LOGIN_RETRY_THRESHOLD = 0.363
DUAL_ROLE_THRESHOLD = 0.55
AMBIGUITY_GAP = 0.05
ENROL_CONSISTENCY = 0.30

ENROL_POSES = 5
AUG_COUNT = 8

LIVENESS_ACTIVE_TIMEOUT = 6   # seconds for head-turn challenge
LIVENESS_FRAMES_NEEDED = 3    # frames for head-turn confirmation

SCAN_RESULT_MAX = 3           # max candidates returned

