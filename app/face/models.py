"""
Face model loader.

Supports:
1. ArcFace (InsightFace architecture) via OpenCV DNN (512-D deep feature vector).
2. SFace via cv2.FaceRecognizerSF (128-D feature vector).
3. YuNet face detector via cv2.FaceDetectorYN (fast 5-point facial landmark detector).
4. Extensible adapters for DeepFace and Dlib (face_recognition) if installed.
"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_detector = None
_recogniser = None
_arcface_net = None
_active_backend = "sface"
_models_ok = False


def load_models(models_dir: Path) -> bool:
    """
    Load face detector (YuNet) and recogniser (ArcFace / SFace) from models_dir.
    Returns True if models are loaded and ready.
    """
    global _detector, _recogniser, _arcface_net, _active_backend, _models_ok
    try:
        import cv2  # type: ignore

        yunet_path = models_dir / "face_detection_yunet_2023mar.onnx"
        sface_path = models_dir / "face_recognition_sface_2021dec.onnx"

        # Check for ArcFace / InsightFace ONNX models
        arcface_candidates = [
            models_dir / "arcface.onnx",
            models_dir / "w600k_r50.onnx",
            models_dir / "arcface_w600k_r50.onnx",
            models_dir / "glintr100.onnx",
            models_dir / "mobilefacenet.onnx",
        ]

        if not yunet_path.exists():
            logger.warning("YuNet ONNX model file not found in %s.", models_dir)
            return False

        _detector = cv2.FaceDetectorYN.create(str(yunet_path), "", (320, 320))

        # Check if an ArcFace ONNX model is present
        for af_path in arcface_candidates:
            if af_path.exists():
                try:
                    _arcface_net = cv2.dnn.readNetFromONNX(str(af_path))
                    _arcface_net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
                    _arcface_net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
                    _active_backend = "arcface"
                    logger.info("ArcFace (InsightFace) ONNX model loaded from %s", af_path)
                    break
                except Exception as e:
                    logger.warning("Found %s but failed to load via cv2.dnn: %s", af_path, e)

        # Also load SFace recogniser for alignment and fallback
        if sface_path.exists():
            _recogniser = cv2.FaceRecognizerSF.create(str(sface_path), "")
            if _arcface_net is None:
                _active_backend = "sface"
                logger.info("SFace recogniser loaded from %s", sface_path)

        _models_ok = _detector is not None and (_recogniser is not None or _arcface_net is not None)
        return _models_ok
    except Exception as exc:
        logger.error("Failed to load face models: %s", exc)
        return False


def get_detector():
    """Return the YuNet detector or None if not loaded."""
    return _detector


def get_recogniser():
    """Return the SFace recogniser or None if not loaded."""
    return _recogniser


def get_arcface_net():
    """Return the ArcFace / InsightFace DNN net or None if not loaded."""
    return _arcface_net


def get_active_backend() -> str:
    """Return the name of the active recognition backend ('arcface', 'sface', 'deepface', 'dlib')."""
    return _active_backend


def models_ready() -> bool:
    return _models_ok


