"""
Face detection and 128-d facial descriptor extraction using OpenCV.
Matches the interface expected by face_service.py (get_embedder, MODELS, band)
while staying under ~20 MB RAM on Render's Free tier.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence
import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MODEL_NAME = "opencv-haar-clahe-v1"


class FaceError(ValueError):
    """Raised when the uploaded photo is invalid or lacks a single clear face."""


class ModelUnavailable(RuntimeError):
    """Raised when OpenCV or its bundled frontal-face cascade is unavailable."""


class OpenCVEmbedder:
    name: str = MODEL_NAME

    def __init__(self) -> None:
        if cv2 is None:
            raise ModelUnavailable("OpenCV is not installed on the server.")
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        self._cascade = cv2.CascadeClassifier(cascade_path)
        if self._cascade.empty():
            raise ModelUnavailable("OpenCV frontal face detector could not be loaded.")

    def embed(self, image_bytes: bytes) -> List[float]:
        """Decode image bytes in memory, detect one face, and return a 128-d unit vector."""
        if not image_bytes:
            raise FaceError("Uploaded file is empty.")
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise FaceError("Photo is too large (maximum size is 5 MB).")

        buf = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if img is None:
            raise FaceError("Could not read image. Please upload a valid JPG or PNG photo.")

        # Cap resolution to 1024 px on longest edge to keep memory low on Render
        h, w = img.shape[:2]
        max_side = max(h, w)
        if max_side > 1024:
            scale = 1024.0 / max_side
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray_eq = cv2.equalizeHist(gray)

        min_face = max(60, min(gray.shape[:2]) // 8)
        faces = self._cascade.detectMultiScale(
            gray_eq,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(min_face, min_face),
        )

        if len(faces) == 0:
            raise FaceError("No clear front-facing face detected. Use good lighting and avoid sunglasses.")
        if len(faces) > 1:
            raise FaceError("Multiple faces detected. Please upload a solo photo of just you.")

        x, y, fw, fh = faces[0]
        # Focus on the inner 80% of the detected box to exclude hair/background
        pad_x = int(fw * 0.10)
        pad_y = int(fh * 0.10)
        x1, y1 = max(0, x + pad_x), max(0, y + pad_y)
        x2, y2 = min(gray.shape[1], x + fw - pad_x), min(gray.shape[0], y + fh - pad_y)
        face_crop = gray[y1:y2, x1:x2]
        if face_crop.size == 0:
            face_crop = gray[y : y + fh, x : x + fw]

        # Normalize lighting via CLAHE and extract 64 intensity + 64 gradient features (128-d)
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

        vec = np.concatenate([low_res, grad_pool]).astype(np.float32)
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return [float(v) for v in vec]


def get_embedder() -> OpenCVEmbedder:
    return OpenCVEmbedder()


def _cosine_index(a: Sequence[float], b: Sequence[float]) -> float:
    """Map cosine similarity [-1, 1] into [0.0, 1.0] for face_service.resemblance_map."""
    va = np.asarray(a, dtype=np.float32).flatten()
    vb = np.asarray(b, dtype=np.float32).flatten()
    if va.shape != vb.shape or va.size == 0:
        return 0.0
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 0:
        return 0.0
    cos = float(np.dot(va, vb) / denom)
    return float(np.clip((cos + 1.0) / 2.0, 0.0, 1.0))


MODELS: Dict[str, Callable[[Sequence[float], Sequence[float]], float]] = {
    MODEL_NAME: _cosine_index,
}


def band(index: float) -> Optional[str]:
    """Convert a 0..1 similarity index into a coarse display badge."""
    if index >= 0.91:
        return "notable"
    if index >= 0.86:
        return "subtle"
    return None
