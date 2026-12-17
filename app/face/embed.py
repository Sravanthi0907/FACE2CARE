"""
Face feature embedding extraction with ArcFace (InsightFace), DeepFace, Dlib, and SFace backends.

Pipeline:
1. Aligned crop via crop_aligned (112x112 standard 5-point landmark affine transform).
2. Feature extraction via ArcFace (512-D) or SFace (128-D).
3. L2-normalization to hypersphere (unit length).
4. Sub-millisecond cosine similarity via matrix dot product.
"""
import logging
import cv2
import numpy as np
from .models import get_recogniser, get_arcface_net, get_active_backend, models_ready
from .detect import crop_aligned

logger = logging.getLogger(__name__)


def extract_embedding(image: np.ndarray, face: dict) -> np.ndarray:
    """
    Extract L2-normalised deep feature vector from face.
    Automatically prioritises ArcFace (512-D) if loaded, falling back to SFace (128-D).
    """
    if not models_ready():
        raise RuntimeError("Face models not loaded.")

    aligned = crop_aligned(image, face)

    # 1. ArcFace / InsightFace ONNX Backbone (512-D)
    arcface_net = get_arcface_net()
    if arcface_net is not None:
        try:
            # Standard ArcFace input preprocessing: (image - 127.5) / 128.0, 112x112 RGB
            blob = cv2.dnn.blobFromImage(
                aligned,
                scalefactor=1.0 / 127.5,
                size=(112, 112),
                mean=(127.5, 127.5, 127.5),
                swapRB=True,
                crop=False
            )
            arcface_net.setInput(blob)
            feature = arcface_net.forward()
            norm = np.linalg.norm(feature)
            if norm > 0:
                feature = feature / norm
            return feature.flatten().astype(np.float32)
        except Exception as exc:
            logger.warning("ArcFace DNN forward pass failed (%s), falling back to SFace.", exc)

    # 2. SFace ONNX Engine (128-D)
    recogniser = get_recogniser()
    if recogniser is not None:
        feature = recogniser.feature(aligned)
        norm = np.linalg.norm(feature)
        if norm > 0:
            feature = feature / norm
        return feature.flatten().astype(np.float32)

    raise RuntimeError("No face recognition model available.")


def extract_deepface_embedding(image: np.ndarray, model_name: str = "ArcFace") -> np.ndarray:
    """
    High-level extraction via DeepFace library (if installed in environment).
    Models supported: 'ArcFace', 'Facenet512', 'VGG-Face'.
    """
    try:
        from deepface import DeepFace  # type: ignore
        res = DeepFace.represent(image, model_name=model_name, enforce_detection=False)
        if res and len(res) > 0:
            vec = np.array(res[0]["embedding"], dtype=np.float32)
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 0 else vec
    except ImportError:
        logger.debug("DeepFace library is not installed.")
    except Exception as exc:
        logger.warning("DeepFace extraction failed: %s", exc)
    return None


def extract_dlib_embedding(image: np.ndarray) -> np.ndarray:
    """
    High-level extraction via face_recognition / dlib (if installed in environment).
    Outputs 128-D vector.
    """
    try:
        import face_recognition  # type: ignore
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        encodings = face_recognition.face_encodings(rgb)
        if encodings:
            vec = np.array(encodings[0], dtype=np.float32)
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 0 else vec
    except ImportError:
        logger.debug("face_recognition / dlib library is not installed.")
    except Exception as exc:
        logger.warning("Dlib extraction failed: %s", exc)
    return None


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """
    Compute cosine similarity between two L2-normalised vectors.
    Range is [-1.0, 1.0].
    """
    va = np.asarray(a, dtype=np.float32).flatten()
    vb = np.asarray(b, dtype=np.float32).flatten()
    return float(np.dot(va, vb))


def compute_centroid(embeddings: list) -> np.ndarray:
    """
    Compute normalised centroid (mean vector, then L2-normalised)
    from a list of embedding vectors.
    """
    arr = np.array(embeddings, dtype=np.float32)
    mean_vec = np.mean(arr, axis=0)
    norm = np.linalg.norm(mean_vec)
    if norm > 0:
        mean_vec = mean_vec / norm
    return mean_vec

