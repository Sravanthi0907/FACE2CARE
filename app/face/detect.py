"""
Face detection using OpenCV YuNet with multi-pass fallback.

Follows Section 7.2:
Pass 1: raw image, score threshold 0.7
Pass 2: CLAHE (LAB L-channel), 0.6
Pass 3: adaptive gamma (0.35 to 0.75 from mean brightness), 0.5
Pass 4: gamma + CLAHE, sensitive threshold down to 0.35 (floor 0.28)
Pass 5: 2x bicubic upscale for small/distant faces, threshold 0.35
Pass 6 (last resort, SCAN ONLY): Haar cascade with synthetic 5-point landmarks

Rules:
- Detection found at pass 3 or later, or score < 0.5, sets quality_flag = 'low_reliability'
- Haar detection ALWAYS sets low_reliability, CAN NEVER be used for enrolment or login,
  and in scan can NEVER produce Strong
- If multiple faces: use largest and warn 'More than one face seen. Using the largest.'
"""
import logging
import cv2
import numpy as np

from app import config as cfg
from .models import get_detector, models_ready

logger = logging.getLogger(__name__)

_haar_cascade = None


def _get_haar():
    """Lazy load default OpenCV Haar cascade."""
    global _haar_cascade
    if _haar_cascade is None:
        try:
            _haar_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )
        except Exception as e:
            logger.warning("Could not load Haar cascade: %s", e)
    return _haar_cascade


def _apply_clahe(image: np.ndarray) -> np.ndarray:
    """Apply CLAHE to the L channel of LAB color space."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    cl = clahe.apply(l)
    merged = cv2.merge((cl, a, b))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def _apply_gamma(image: np.ndarray, gamma: float) -> np.ndarray:
    """Apply gamma correction via lookup table."""
    inv_gamma = 1.0 / max(gamma, 0.01)
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype("uint8")
    return cv2.LUT(image, table)


def _calculate_adaptive_gamma(gray: np.ndarray) -> float:
    """Calculate gamma between 0.35 and 0.75 based on mean brightness."""
    mean_val = float(np.mean(gray))
    # If dark (mean < 128), lower gamma to brighten; clamp between 0.35 and 0.75
    norm_val = mean_val / 255.0
    gamma = 0.35 + (norm_val * 0.40)
    return float(np.clip(gamma, 0.35, 0.75))


def detect_face_multipass(image: np.ndarray, is_scan: bool = False) -> dict | None:
    """
    Run 6-pass detection pipeline in order, stopping at first success.
    Returns parsed face dict or None.
    Dict includes:
      bbox: (x, y, w, h)
      landmarks: list of 5 (x, y) coordinates
      score: float
      pass_num: 1..6
      low_reliability: bool
      is_haar: bool
      multiple_faces: bool
      warning: str or None
    """
    if not models_ready():
        raise RuntimeError("Face models not loaded.")

    detector = get_detector()
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image

    def _run_yunet(img_to_test, score_th):
        th_h, th_w = img_to_test.shape[:2]
        detector.setInputSize((th_w, th_h))
        detector.setScoreThreshold(score_th)
        _, faces = detector.detect(img_to_test)
        if faces is not None and len(faces) > 0:
            return faces
        return None

    # Pass 1: raw image, score threshold 0.7
    f1 = _run_yunet(image, 0.7)
    if f1 is not None:
        return _select_best_face(f1, pass_num=1, scale=1.0)

    # Pass 2: CLAHE (LAB L-channel), 0.6
    img_clahe = _apply_clahe(image)
    f2 = _run_yunet(img_clahe, 0.6)
    if f2 is not None:
        return _select_best_face(f2, pass_num=2, scale=1.0)

    # Pass 3: adaptive gamma, 0.5
    gamma = _calculate_adaptive_gamma(gray)
    img_gamma = _apply_gamma(image, gamma)
    f3 = _run_yunet(img_gamma, 0.5)
    if f3 is not None:
        return _select_best_face(f3, pass_num=3, scale=1.0)

    # Pass 4: gamma + CLAHE, sensitive threshold 0.35
    img_gamma_clahe = _apply_clahe(img_gamma)
    f4 = _run_yunet(img_gamma_clahe, 0.35)
    if f4 is not None:
        return _select_best_face(f4, pass_num=4, scale=1.0)

    # Pass 5: 2x bicubic upscale for small or distant faces, threshold 0.35
    img_upscaled = cv2.resize(image, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
    f5 = _run_yunet(img_upscaled, 0.35)
    if f5 is not None:
        return _select_best_face(f5, pass_num=5, scale=0.5)

    # Pass 6 (last resort, SCAN ONLY): Haar cascade with synthetic 5 landmarks
    if is_scan:
        haar = _get_haar()
        if haar is not None:
            haar_faces = haar.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=4, minSize=(cfg.SCAN_MIN_BOX, cfg.SCAN_MIN_BOX)
            )
            if len(haar_faces) > 0:
                # Pick largest
                largest = max(haar_faces, key=lambda b: b[2] * b[3])
                hx, hy, hw, hh = [int(v) for v in largest]
                # Synthetic 5 landmarks
                landmarks = [
                    [float(hx + 0.30 * hw), float(hy + 0.35 * hh)],  # right eye
                    [float(hx + 0.70 * hw), float(hy + 0.35 * hh)],  # left eye
                    [float(hx + 0.50 * hw), float(hy + 0.55 * hh)],  # nose
                    [float(hx + 0.35 * hw), float(hy + 0.75 * hh)],  # right mouth
                    [float(hx + 0.65 * hw), float(hy + 0.75 * hh)],  # left mouth
                ]
                warn = "More than one face seen. Using the largest." if len(haar_faces) > 1 else None
                return {
                    "bbox": (hx, hy, hw, hh),
                    "landmarks": landmarks,
                    "score": 0.30,
                    "pass_num": 6,
                    "low_reliability": True,
                    "is_haar": True,
                    "multiple_faces": len(haar_faces) > 1,
                    "warning": warn,
                }

    return None


def _select_best_face(faces_array, pass_num: int, scale: float = 1.0) -> dict:
    """Select the largest face among candidates and parse properties."""
    num_faces = len(faces_array)
    # Each row: [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, x_rc, y_rc, x_lc, y_lc, score]
    largest_face = max(faces_array, key=lambda f: f[2] * f[3])

    x = int(largest_face[0] * scale)
    y = int(largest_face[1] * scale)
    w = int(largest_face[2] * scale)
    h = int(largest_face[3] * scale)
    score = float(largest_face[-1])

    # 5 landmarks
    raw_lm = largest_face[4:14].reshape(5, 2)
    landmarks = [[float(pt[0] * scale), float(pt[1] * scale)] for pt in raw_lm]

    # Rules: pass 3 or later, or score < 0.5 -> low_reliability
    low_reliability = (pass_num >= 3) or (score < 0.5)
    warn = "More than one face seen. Using the largest." if num_faces > 1 else None

    return {
        "bbox": (x, y, w, h),
        "landmarks": landmarks,
        "score": score,
        "pass_num": pass_num,
        "low_reliability": low_reliability,
        "is_haar": False,
        "multiple_faces": num_faces > 1,
        "warning": warn,
    }


def crop_aligned(image: np.ndarray, face: dict) -> np.ndarray:
    """
    Use SFace alignCrop to produce a 112x112 aligned face crop.
    Alignment standardises roll, pitch, and scale.
    """
    from .models import get_recogniser
    recogniser = get_recogniser()
    if recogniser is None:
        raise RuntimeError("Recogniser not loaded.")

    bbox = face["bbox"]
    lm = np.array(face["landmarks"]).flatten()
    score = face["score"]
    face_row = np.array([*bbox, *lm, score], dtype=np.float32)
    return recogniser.alignCrop(image, face_row)
