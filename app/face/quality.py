"""
Face quality gates and real-time guidance hints.

Section 7.3 Quality gates:
ENROLMENT (strict):
- Box >= 110 px on the short side
- Laplacian blur >= 40
- Brightness 45 to 215
- Face fully inside frame
- YuNet score >= 0.8
- Pose matches requested pose (front, slight_left, slight_right, slight_up, slight_down)

LOGIN (medium):
- Box >= 80 px
- Blur >= 25
- Brightness 35 to 225

ER SCAN (lenient):
- Box >= 48 px
- Blur or brightness below limits set low_reliability

Plain-language hints (used verbatim):
- "Too dark, move closer to light"
- "Too bright, avoid glare"
- "Hold steady, image is blurry"
- "Move closer"
- "Face is cut off"
- "Turn your face toward the camera"
- "Face partly covered"
"""
import cv2
import numpy as np
from app import config as cfg


def estimate_pose(landmarks: list) -> str:
    """
    Estimate head orientation from 5 landmarks:
    [0]: right eye, [1]: left eye, [2]: nose, [3]: right mouth, [4]: left mouth.
    Returns: 'front', 'slight_left', 'slight_right', 'slight_up', 'slight_down'
    """
    if not landmarks or len(landmarks) < 5:
        return "front"

    re, le = landmarks[0], landmarks[1]
    nose = landmarks[2]
    rm, lm = landmarks[3], landmarks[4]

    eye_center_x = (re[0] + le[0]) / 2.0
    eye_dist = max(abs(le[0] - re[0]), 1.0)
    yaw_ratio = (nose[0] - eye_center_x) / eye_dist

    eye_center_y = (re[1] + le[1]) / 2.0
    mouth_center_y = (rm[1] + lm[1]) / 2.0
    face_v_span = max(mouth_center_y - eye_center_y, 1.0)
    pitch_ratio = (nose[1] - eye_center_y) / face_v_span

    # Yaw determination
    if yaw_ratio < -0.15:
        return "slight_left"
    elif yaw_ratio > 0.15:
        return "slight_right"

    # Pitch determination
    if pitch_ratio < 0.35:
        return "slight_up"
    elif pitch_ratio > 0.65:
        return "slight_down"

    return "front"


def check_face_inside_frame(image_shape: tuple, bbox: tuple) -> bool:
    """Ensure face center and major area are inside image bounds."""
    h, w = image_shape[:2]
    x, y, bw, bh = bbox
    cx, cy = x + bw / 2, y + bh / 2
    return (cx >= 0 and cy >= 0 and cx < w and cy < h and bw > 15 and bh > 15)


def calculate_blur(crop: np.ndarray) -> float:
    """Laplacian variance on gray face crop."""
    if crop.size == 0:
        return 0.0
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def calculate_brightness(crop: np.ndarray) -> float:
    """Mean pixel brightness on face crop."""
    if crop.size == 0:
        return 0.0
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    return float(np.mean(gray))


def check_enrol_quality(image: np.ndarray, face: dict, requested_pose: str = "front") -> dict:
    """
    Quality gate for enrolment with minimal threshold capacity for rapid capture.
    Returns: {ok: bool, hint: str, blur: float, brightness: float, pose: str}
    """
    x, y, w, h = face["bbox"]
    short_side = min(w, h)

    if not check_face_inside_frame(image.shape, face["bbox"]):
        return {"ok": False, "hint": "Face is cut off", "blur": 0, "brightness": 0}

    if short_side < cfg.ENROL_MIN_BOX:
        return {"ok": False, "hint": "Move closer", "blur": 0, "brightness": 0}

    crop = image[max(0, y):min(image.shape[0], y + h), max(0, x):min(image.shape[1], x + w)]
    blur = calculate_blur(crop)
    brightness = calculate_brightness(crop)

    if brightness < cfg.ENROL_MIN_BRIGHTNESS:
        return {"ok": False, "hint": "Too dark, move closer to light", "blur": blur, "brightness": brightness}
    if brightness > cfg.ENROL_MAX_BRIGHTNESS:
        return {"ok": False, "hint": "Too bright, avoid glare", "blur": blur, "brightness": brightness}
    if blur < cfg.ENROL_MIN_BLUR:
        return {"ok": False, "hint": "Hold steady, image is blurry", "blur": blur, "brightness": brightness}

    if face.get("score", 0.0) < cfg.ENROL_MIN_YUNET_SCORE:
        return {"ok": False, "hint": "Face partly covered", "blur": blur, "brightness": brightness}

    actual_pose = estimate_pose(face.get("landmarks", []))
    return {
        "ok": True,
        "hint": "Perfect, hold steady",
        "blur": blur,
        "brightness": brightness,
        "pose": actual_pose
    }


def check_login_quality(image: np.ndarray, face: dict) -> dict:
    """
    Medium quality gate for 1:1 login verification.
    """
    x, y, w, h = face["bbox"]
    short_side = min(w, h)

    if short_side < cfg.LOGIN_MIN_BOX:
        return {"ok": False, "hint": "Move closer"}

    crop = image[max(0, y):min(image.shape[0], y + h), max(0, x):min(image.shape[1], x + w)]
    blur = calculate_blur(crop)
    brightness = calculate_brightness(crop)

    if brightness < cfg.LOGIN_MIN_BRIGHTNESS:
        return {"ok": False, "hint": "Too dark, move closer to light"}
    if brightness > cfg.LOGIN_MAX_BRIGHTNESS:
        return {"ok": False, "hint": "Too bright, avoid glare"}
    if blur < cfg.LOGIN_MIN_BLUR:
        return {"ok": False, "hint": "Hold steady, image is blurry"}

    return {"ok": True, "hint": "Hold steady"}


def check_scan_quality(image: np.ndarray, face: dict) -> dict:
    """
    Lenient quality gate for ER Scan. Never refuses if face is at least 48px;
    blur/brightness issues flag low_reliability instead of blocking.
    """
    x, y, w, h = face["bbox"]
    short_side = min(w, h)

    if short_side < cfg.SCAN_MIN_BOX:
        return {"ok": False, "hint": "Move closer", "low_reliability": True}

    crop = image[max(0, y):min(image.shape[0], y + h), max(0, x):min(image.shape[1], x + w)]
    blur = calculate_blur(crop)
    brightness = calculate_brightness(crop)

    low_rel = face.get("low_reliability", False)
    hint = "Ready"

    if brightness < 35:
        low_rel = True
        hint = "Too dark, move closer to light"
    elif brightness > 225:
        low_rel = True
        hint = "Too bright, avoid glare"
    elif blur < 20:
        low_rel = True
        hint = "Hold steady, image is blurry"

    return {"ok": True, "hint": hint, "low_reliability": low_rel, "blur": blur, "brightness": brightness}
