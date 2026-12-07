"""
Face-resemblance business logic: consent, encrypted storage, resemblance lookup.

Privacy rules enforced here
1. Explicit, separate consent is required to enrol (not bundled with signup).
2. The photo is NEVER stored. It is decoded in memory, turned into an embedding, and discarded.
3. Embeddings are encrypted at rest (Fernet). Set FACE_ENC_KEY in production (secret manager).
4. Deleting the face data = withdrawing consent; it also cascades when the account is deleted.
5. Only a coarse band ("subtle"/"notable") ever leaves the server. Never the embedding or a number.
6. Resemblance only appears when BOTH people have opted in, and it is never a filter.
"""
from __future__ import annotations
import os
from array import array
from typing import Dict, List, Optional, Tuple

import db
import face

CONSENT_VERSION = "face-v1"
# Max bonus (in score points, out of 100) that resemblance can add to the ranking. 0 = display only.
WEIGHT = float(os.environ.get("RESEMBLANCE_WEIGHT", "0.05"))


class ConsentRequired(PermissionError):
    pass


# ---------------------------------------------------------------- encryption
_fernet = None


def _get_fernet():
    global _fernet
    if _fernet is None:
        from cryptography.fernet import Fernet
        key = os.environ.get("FACE_ENC_KEY")
        if not key:  # dev convenience only; production must supply FACE_ENC_KEY
            path = os.environ.get("FACE_KEY_FILE", ".face_key")
            if os.path.exists(path):
                key = open(path).read().strip()
            else:
                key = Fernet.generate_key().decode()
                with open(path, "w") as f:
                    f.write(key)
                os.chmod(path, 0o600)
        _fernet = Fernet(key.encode() if isinstance(key, str) else key)
    return _fernet


def encode_vector(vec: List[float]) -> bytes:
    return _get_fernet().encrypt(array("f", vec).tobytes())


def decode_vector(blob: bytes) -> List[float]:
    a = array("f")
    a.frombytes(_get_fernet().decrypt(blob))
    return list(a)


# ---------------------------------------------------------------- public API
def status(user_id: int) -> dict:
    row = db.get_face(user_id)
    if row is None:
        return {"enrolled": False}
    return {"enrolled": True, "model": row["model"],
            "consent_at": row["consent_at"], "consent_version": row["consent_version"]}


def enroll(user_id: int, image_bytes: bytes, consent: bool) -> dict:
    if not consent:
        raise ConsentRequired("Explicit consent is required to process your face photo.")
    embedder = face.get_embedder()
    vec = embedder.embed(image_bytes)          # raises FaceError / ModelUnavailable
    db.save_face(user_id, encode_vector(vec), embedder.name, CONSENT_VERSION)
    return status(user_id)                      # image_bytes goes out of scope here: never persisted


def delete(user_id: int) -> None:
    db.delete_face(user_id)


def resemblance_map(me_id: int, candidate_ids: List[int]) -> Dict[int, Tuple[Optional[str], float]]:
    """{candidate_id: (band or None, index 0..1)} for candidates who ALSO opted in and used the same model."""
    mine = db.get_face(me_id)
    if mine is None or mine["model"] not in face.MODELS:
        return {}
    my_vec = decode_vector(mine["embedding"])
    index_fn = face.MODELS[mine["model"]]
    out = {}
    for row in db.get_faces(candidate_ids):
        if row["model"] != mine["model"]:
            continue  # embeddings from different models are not comparable
        idx = index_fn(my_vec, decode_vector(row["embedding"]))
        out[row["user_id"]] = (face.band(idx), idx)
    return out
