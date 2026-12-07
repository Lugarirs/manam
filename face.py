"""
Face embedding backends + a model-specific "resemblance index".

Design notes
- Similarity maths is pure Python, so the API and tests run without any ML library.
  Only the embedders (which turn a photo into a vector) need heavy dependencies,
  and they are imported lazily.
- Raw distances are NOT comparable across models, so each model has its own function that
  maps a pair of embeddings to a 0..1 "resemblance index". The calibration constants below
  are PROVISIONAL starting points. Re-calibrate on real photos of your users before launch.
- The index is deliberately turned into a coarse band ("subtle" / "notable") for display.
"""
from __future__ import annotations
import hashlib, io, math, os
from typing import List, Optional

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000
MIN_FACE_PX = 80


class FaceError(ValueError):
    """Photo problems the user can fix (no face, several faces, too small, unreadable)."""


class ModelUnavailable(RuntimeError):
    """Face model library is not installed on the server."""


# ------------------------------------------------------------------ similarity
def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def euclid(a: List[float], b: List[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def index_dlib(a, b) -> float:
    # dlib/face_recognition: same person is usually < 0.6 distance, strangers ~0.9-1.1.
    return _clamp((0.95 - euclid(a, b)) / 0.35)


def index_arcface(a, b) -> float:
    # ArcFace-style embeddings: strangers ~0.0-0.2 cosine, look-alikes ~0.25-0.4, same person > 0.45.
    return _clamp(cosine(a, b) / 0.45)


MODELS = {
    "face_recognition": index_dlib,
    "insightface": index_arcface,
    "fake": index_arcface,  # tests / local demo only
}

BAND_NOTABLE = 0.50
BAND_SUBTLE = 0.25


def band(index: float) -> Optional[str]:
    if index >= BAND_NOTABLE:
        return "notable"
    if index >= BAND_SUBTLE:
        return "subtle"
    return None


# ------------------------------------------------------------------ image loading
def _load_rgb(data: bytes):
    if len(data) > MAX_IMAGE_BYTES:
        raise FaceError("Photo is too large (max 5 MB).")
    try:
        from PIL import Image, ImageOps
        import numpy as np
    except ImportError as e:
        raise ModelUnavailable("Image libraries (Pillow, numpy) are not installed.") from e
    try:
        img = Image.open(io.BytesIO(data))
        if img.size[0] * img.size[1] > MAX_PIXELS:
            raise FaceError("Image dimensions are too large.")
        img = ImageOps.exif_transpose(img).convert("RGB")  # also strips EXIF/GPS: we never keep the file
    except FaceError:
        raise
    except Exception:
        raise FaceError("Could not read the image. Please upload a JPG or PNG photo.")
    img.thumbnail((1600, 1600))
    return np.asarray(img)


# ------------------------------------------------------------------ embedders
class DlibEmbedder:
    """Default. `pip install face_recognition` (needs dlib/cmake). Models are permissively licensed."""
    name = "face_recognition"

    def embed(self, data: bytes) -> List[float]:
        try:
            import face_recognition
        except ImportError as e:
            raise ModelUnavailable("face_recognition is not installed on the server.") from e
        img = _load_rgb(data)
        locs = face_recognition.face_locations(img, model="hog")
        if not locs:
            raise FaceError("No face found. Use a clear, front-facing photo in good light.")
        if len(locs) > 1:
            raise FaceError("More than one face found. Please upload a photo of just you.")
        top, right, bottom, left = locs[0]
        if min(bottom - top, right - left) < MIN_FACE_PX:
            raise FaceError("Your face is too small in the photo. Move closer or crop the image.")
        enc = face_recognition.face_encodings(img, known_face_locations=locs, num_jitters=1)[0]
        return [float(x) for x in enc]


class InsightFaceEmbedder:
    """Higher accuracy (ArcFace). NOTE: the pretrained 'buffalo_l' weights are licensed for
    NON-COMMERCIAL use only. Do not use them in a commercial product without a licence."""
    name = "insightface"
    _app = None

    def _get_app(self):
        if InsightFaceEmbedder._app is None:
            try:
                from insightface.app import FaceAnalysis
            except ImportError as e:
                raise ModelUnavailable("insightface is not installed on the server.") from e
            app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
            app.prepare(ctx_id=-1, det_size=(640, 640))
            InsightFaceEmbedder._app = app
        return InsightFaceEmbedder._app

    def embed(self, data: bytes) -> List[float]:
        img = _load_rgb(data)
        faces = [f for f in self._get_app().get(img[:, :, ::-1]) if f.det_score >= 0.6]
        if not faces:
            raise FaceError("No face found. Use a clear, front-facing photo in good light.")
        if len(faces) > 1:
            raise FaceError("More than one face found. Please upload a photo of just you.")
        x1, y1, x2, y2 = faces[0].bbox
        if min(x2 - x1, y2 - y1) < MIN_FACE_PX:
            raise FaceError("Your face is too small in the photo. Move closer or crop the image.")
        return [float(x) for x in faces[0].normed_embedding]


class FakeEmbedder:
    """Deterministic stand-in for tests and demos. NEVER use in production.
    A body starting with b'VEC:' carries an explicit vector, e.g. b'VEC:1,0,0'."""
    name = "fake"

    def embed(self, data: bytes) -> List[float]:
        if data.startswith(b"VEC:"):
            return [float(x) for x in data[4:].decode().split(",")]
        h = hashlib.sha256(data).digest() * 4
        return [(b - 127.5) / 127.5 for b in h[:128]]


_EMBEDDERS = {"face_recognition": DlibEmbedder, "insightface": InsightFaceEmbedder, "fake": FakeEmbedder}
_cache = {}


def get_embedder():
    name = os.environ.get("FACE_MODEL", "face_recognition")
    if name not in _EMBEDDERS:
        raise ModelUnavailable(f"Unknown FACE_MODEL '{name}'. Options: {sorted(_EMBEDDERS)}")
    if name not in _cache:
        _cache[name] = _EMBEDDERS[name]()
    return _cache[name]
