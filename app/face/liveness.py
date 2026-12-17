"""
Passive and active liveness detection (Section 7.9).

Passive (every login and scan):
- 2D FFT high-frequency energy ratio (detects screen pixel grids, moire patterns)
- Colour dispersion across HSV and YCrCb (detects flat printed photo)
- Outputs liveness_score (0.0 to 1.0) and pass/fail (threshold 0.40)
- In ER SCAN: only warns ("Possible photo or screen detected") and never blocks

Active (LOGIN and ENROLMENT only):
- Random head-turn challenge (left or right) measured by nose-landmark offset
  relative to the eyes across 3 to 5 frames within 6 seconds.
- Can be disabled in settings for demos.
"""
import cv2
import numpy as np


def compute_fft_energy_ratio(gray: np.ndarray) -> float:
    """
    2D FFT high-frequency energy ratio.
    Screens and printed paper halftone grids show high-frequency anomalies or grid spikes.
    """
    if gray.size == 0:
        return 0.5
    resized = cv2.resize(gray, (128, 128))
    f = np.fft.fft2(resized)
    fshift = np.fft.fftshift(f)
    magnitude = np.abs(fshift)

    # Low frequency center mask (radius 20)
    cy, cx = 64, 64
    y, x = np.ogrid[:128, :128]
    dist_from_center = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    low_freq_mask = dist_from_center <= 20

    total_energy = np.sum(magnitude)
    if total_energy == 0:
        return 0.5
    high_freq_energy = np.sum(magnitude[~low_freq_mask])
    ratio = float(high_freq_energy / total_energy)
    return ratio


def compute_color_dispersion(crop: np.ndarray) -> float:
    """
    Color dispersion across HSV and YCrCb spaces.
    Real skin has rich, continuous chromatic gradients; flat prints and screens have compressed variance.
    """
    if crop.size == 0 or crop.ndim != 3:
        return 0.5

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    ycrcb = cv2.cvtColor(crop, cv2.COLOR_BGR2YCrCb)

    # Standard deviations of saturation, Cr and Cb
    sat_std = float(np.std(hsv[:, :, 1]))
    cr_std = float(np.std(ycrcb[:, :, 1]))
    cb_std = float(np.std(ycrcb[:, :, 2]))

    # Normalise into combined dispersion metric
    # Natural skin typically has sat_std ~ 20-50, cr_std ~ 8-20, cb_std ~ 6-18
    dispersion = (sat_std / 50.0 + cr_std / 20.0 + cb_std / 20.0) / 3.0
    return float(np.clip(dispersion, 0.0, 1.0))


def passive_liveness(image: np.ndarray, face: dict) -> dict:
    """
    Compute passive liveness score.
    Returns: {score: float, is_live: bool, warning: str or None}
    """
    x, y, w, h = face["bbox"]
    crop = image[max(0, y):min(image.shape[0], y + h), max(0, x):min(image.shape[1], x + w)]
    if crop.size == 0:
        return {"score": 0.0, "is_live": False, "warning": "Face crop invalid"}

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop

    fft_ratio = compute_fft_energy_ratio(gray)
    color_disp = compute_color_dispersion(crop)

    # Heuristic score calculation:
    # Natural face FFT ratio is usually between 0.30 and 0.65; abnormal grids drive it > 0.70 or < 0.20
    fft_score = 1.0 - abs(fft_ratio - 0.45) * 2.0
    fft_score = float(np.clip(fft_score, 0.0, 1.0))

    score = 0.5 * fft_score + 0.5 * color_disp
    is_live = score >= 0.35
    warn = None if is_live else "Possible photo or screen detected"

    return {
        "score": round(score, 3),
        "is_live": is_live,
        "warning": warn
    }


def verify_active_challenge(landmarks: list, challenge_direction: str) -> bool:
    """
    Check if face orientation matches active challenge ('left' or 'right').
    Nose offset relative to eye midpoint:
      eye_mid_x = (landmarks[0][0] + landmarks[1][0]) / 2.0
      eye_dist = abs(landmarks[1][0] - landmarks[0][0])
      offset = (landmarks[2][0] - eye_mid_x) / eye_dist
    """
    if not landmarks or len(landmarks) < 5:
        return False

    re, le = landmarks[0], landmarks[1]
    nose = landmarks[2]

    eye_mid_x = (re[0] + le[0]) / 2.0
    eye_dist = max(abs(le[0] - re[0]), 1.0)
    offset = (nose[0] - eye_mid_x) / eye_dist

    if challenge_direction == "left":
        # Turning left moves nose to the left in mirrored coordinate frame
        return offset < -0.10
    elif challenge_direction == "right":
        # Turning right moves nose to the right
        return offset > 0.10

    return False
