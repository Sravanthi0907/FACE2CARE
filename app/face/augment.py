"""
Enrolment augmentations from the FRONT capture only (Section 7.5).

Generates 8 variants:
1. CLAHE (local contrast equalization)
2. Low-resolution (downscaled then upscaled)
3. Dark gamma (gamma = 0.45)
4. Glare gamma (gamma = 1.50)
5. Motion blur (linear horizontal blur kernel)
6. Tilt +8 degrees
7. Tilt -8 degrees
8. Partial occlusion mask (simulating mask/bandage on lower face)
9. Mirror (horizontal flip)

Stored in SEPARATE augmented_enc column in database.
Augmentations are simulations, not real trauma images.
"""
import cv2
import numpy as np


def generate_front_augmentations(front_image: np.ndarray) -> list[np.ndarray]:
    """
    Generate simulated variants from the front-pose capture.
    Returns list of transformed images.
    """
    h, w = front_image.shape[:2]
    augmented = []

    # 1. CLAHE
    try:
        lab = cv2.cvtColor(front_image, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        cl = clahe.apply(l)
        merged = cv2.merge((cl, a, b))
        augmented.append(cv2.cvtColor(merged, cv2.COLOR_LAB2BGR))
    except Exception:
        pass

    # 2. Low-resolution simulation
    try:
        small = cv2.resize(front_image, (max(16, w // 3), max(16, h // 3)), interpolation=cv2.INTER_LINEAR)
        low_res = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
        augmented.append(low_res)
    except Exception:
        pass

    # 3. Dark gamma (0.45)
    try:
        inv_gamma = 1.0 / 0.45
        table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype("uint8")
        augmented.append(cv2.LUT(front_image, table))
    except Exception:
        pass

    # 4. Glare gamma (1.50)
    try:
        inv_gamma = 1.0 / 1.50
        table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype("uint8")
        augmented.append(cv2.LUT(front_image, table))
    except Exception:
        pass

    # 5. Motion blur (horizontal 9px)
    try:
        kernel = np.zeros((9, 9))
        kernel[4, :] = 1.0 / 9.0
        augmented.append(cv2.filter2D(front_image, -1, kernel))
    except Exception:
        pass

    # 6. Tilt +8 degrees
    try:
        M_pos = cv2.getRotationMatrix2D((w / 2, h / 2), 8.0, 1.0)
        augmented.append(cv2.warpAffine(front_image, M_pos, (w, h), borderMode=cv2.BORDER_REFLECT))
    except Exception:
        pass

    # 7. Tilt -8 degrees
    try:
        M_neg = cv2.getRotationMatrix2D((w / 2, h / 2), -8.0, 1.0)
        augmented.append(cv2.warpAffine(front_image, M_neg, (w, h), borderMode=cv2.BORDER_REFLECT))
    except Exception:
        pass

    # 8. Partial occlusion mask (simulating lower face covering)
    try:
        occ = front_image.copy()
        occ_y = int(h * 0.65)
        occ[occ_y:h, :] = 120  # Neutral gray bandage/mask simulation
        augmented.append(occ)
    except Exception:
        pass

    # 9. Mirror (horizontal flip)
    try:
        augmented.append(cv2.flip(front_image, 1))
    except Exception:
        pass

    return augmented
