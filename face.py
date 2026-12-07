"""
Lightweight face detection & 128-d facial descriptor extraction using OpenCV.
Runs entirely in memory with ~15 MB RAM overhead (safe for Render's 512 MB Free tier).
"""
from __future__ import annotations

from typing import Optional, Sequence, Union
import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
EMBEDDING_DIM = 128


class FaceError(Exception):
    """Raised when the uploaded photo is invalid or does not contain exactly one clear face."""


class ModelUnavailable(Exception):
    """Raised when OpenCV or its bundled face detector cannot be loaded."""


def is_available() -> bool:
    return cv2 is not None


def _get_cascade():
    if cv2 is None:
        raise ModelUnavailable("OpenCV is not installed on the server.")
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(cascade_path)
    if cascade.empty():
        raise ModelUnavailable("OpenCV frontal face model could not be loaded.")
    return cascade


def extract_embedding(data: bytes) -> np.ndarray:
    """
    Validate a solo front-facing photo in memory and return a 128-d unit float32 vector.
    Raises FaceError for bad photos/no face/multiple faces, or ModelUnavailable if OpenCV is missing.
    """
    if not data:
        raise FaceError("Uploaded file is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        raise FaceError("Photo is too large (maximum size is 5 MB).")

    cascade = _get_cascade()

    buf = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if img is None:
        raise FaceError("Could not read image. Please upload a valid JPG or PNG photo.")

    # Cap max dimension to 1024 px to keep RAM usage low on Render Free tier
    h, w = img.shape[:2]
    max_side = max(h, w)
    if max_side > 1024:
        scale = 1024.0 / max_side
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray_eq = cv2.equalizeHist(gray)

    min_face = max(60, min(gray.shape[:2]) // 8)
    faces = cascade.detectMultiScale(
        gray_eq,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(min_face, min_face),
    )

    if len(faces) == 0:
        raise FaceError("No clear front-facing face detected. Use good lighting and avoid sunglasses.")
    if len(faces) > 1:
        raise FaceError("Multiple faces detected. Please upload a clear solo photo of just you.")

    x, y, fw, fh = faces[0]
    # Trim outer 10% border to focus on inner facial features rather than background
    pad_x = int(fw * 0.10)
    pad_y = int(fh * 0.10)
    x1, y1 = max(0, x + pad_x), max(0, y + pad_y)
    x2, y2 = min(gray.shape[1], x + fw - pad_x), min(gray.shape[0], y + fh - pad_y)
    face_crop = gray[y1:y2, x1:x2]
    if face_crop.size == 0:
        face_crop = gray[y : y + fh, x : x + fw]

    # Normalize local lighting with CLAHE and build a compact 128-d descriptor (64 intensity + 64 gradient)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    norm_face = clahe.apply(cv2.resize(face_crop, (32, 32), interpolation=cv2.INTER_AREA))
    blurred = cv2.GaussianBlur(norm_face, (3, 3), 0).astype(np.float32)

    low_res = cv2.resize(blurred, (8, 8), interpolation=cv2.INTER_AREA).flatten()
    low_res = (low_res - low_res.mean()) / (low_res.std() + 1e-6)

    gx = cv2.Sobel(blurred, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blurred, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(gx * gx + gy * gy)
    grad_pool = cv2.resize(grad_mag, (8, 8), interpolation=cv2.INTER_AREA).flatten()
    grad_pool = (grad_pool - grad_pool.mean()) / (grad_pool.std() + 1e-6)

    vec = np.concatenate([low_res, grad_pool]).astype(np.float32)  # 128 dims
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


# Common aliases so existing face_service.py callers work without renaming
encode_face = extract_embedding
compute_embedding = extract_embedding
embed_face = extract_embedding


def cosine_similarity(
    a: Union[np.ndarray, Sequence[float]],
    b: Union[np.ndarray, Sequence[float]],
) -> float:
    va = np.asarray(a, dtype=np.float32).flatten()
    vb = np.asarray(b, dtype=np.float32).flatten()
    if va.shape != vb.shape or va.size == 0:
        return 0.0
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    return float(np.dot(va, vb) / denom) if denom > 0 else 0.0


def resemblance_label(
    a: Union[np.ndarray, Sequence[float]],
    b: Union[np.ndarray, Sequence[float]],
) -> Optional[str]:
    """Return 'notable', 'subtle', or None based on cosine similarity."""
    sim = cosine_similarity(a, b)
    if sim >= 0.86:
        return "notable"
    if sim >= 0.78:
        return "subtle"
    return None
