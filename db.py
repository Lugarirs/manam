"""SQLite storage layer (stdlib only). Swap for Postgres/SQLAlchemy later."""
from __future__ import annotations
import hashlib, hmac, json, os, secrets, sqlite3
from contextlib import contextmanager
from typing import Optional

DB_PATH = os.environ.get("DATING_DB", "dating.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name          TEXT NOT NULL,
    age           INTEGER NOT NULL,
    gender        TEXT NOT NULL,
    interested_in TEXT NOT NULL,          -- JSON list of genders
    city          TEXT NOT NULL,
    min_age       INTEGER,
    max_age       INTEGER,
    answers       TEXT NOT NULL DEFAULT '{}',     -- JSON {question_id: value}
    importance    TEXT NOT NULL DEFAULT '{}',     -- JSON {dimension: 0..3}
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_users_city ON users(city);
CREATE TABLE IF NOT EXISTS swipes (
    from_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    to_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action     TEXT NOT NULL CHECK (action IN ('like','pass')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (from_id, to_id)
);
CREATE INDEX IF NOT EXISTS idx_swipes_to ON swipes(to_id, action);
CREATE TABLE IF NOT EXISTS ai_consent (
    user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    enabled    INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ai_cache (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ctx_hash   TEXT NOT NULL,
    payload    TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, target_id)
);
CREATE TABLE IF NOT EXISTS ai_usage (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day     TEXT NOT NULL,
    n       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS trusted_contacts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    email      TEXT,
    phone      TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS safe_dates (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    match_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    place           TEXT NOT NULL,
    starts_at       TEXT NOT NULL,
    expected_end    TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'planned'
                    CHECK (status IN ('planned','active','safe','alert','cancelled')),
    share_token     TEXT UNIQUE NOT NULL,
    alert_at        TEXT,
    last_checkin_at TEXT,
    alerted_at      TEXT,
    contact_ids     TEXT NOT NULL DEFAULT '[]',
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_safe_dates_active ON safe_dates(status, alert_at);
CREATE TABLE IF NOT EXISTS outbox (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    contact_id INTEGER,
    channel    TEXT NOT NULL,
    to_addr    TEXT NOT NULL,
    subject    TEXT NOT NULL,
    body       TEXT NOT NULL,
    status     TEXT NOT NULL,
    error      TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS face_data (
    user_id         INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    embedding       BLOB NOT NULL,            -- Fernet-encrypted float32 vector. No photo is ever stored.
    model           TEXT NOT NULL,
    consent_version TEXT NOT NULL,
    consent_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db() -> None:
    with conn() as c:
        c.executescript(SCHEMA)


# ---- passwords (scrypt, per-user salt) ----
def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return salt.hex() + "$" + dk.hex()


def verify_password(pw: str, stored: str) -> bool:
    salt_hex, dk_hex = stored.split("$")
    dk = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(dk.hex(), dk_hex)


# ---- users ----
def create_user(email, password, name, age, gender, interested_in, city,
                min_age=None, max_age=None) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO users (email,password_hash,name,age,gender,interested_in,city,min_age,max_age)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (email.lower(), hash_password(password), name, age, gender,
             json.dumps(interested_in), city.strip().lower(), min_age, max_age))
        return cur.lastrowid


def get_user_by_email(email: str) -> Optional[sqlite3.Row]:
    with conn() as c:
        return c.execute("SELECT * FROM users WHERE email=?", (email.lower(),)).fetchone()


def get_user(user_id: int) -> Optional[sqlite3.Row]:
    with conn() as c:
        return c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()


def save_answers(user_id: int, answers: dict, importance: dict) -> None:
    with conn() as c:
        c.execute("UPDATE users SET answers=?, importance=? WHERE id=?",
                  (json.dumps(answers), json.dumps(importance), user_id))


def candidates_for(me: sqlite3.Row) -> list[sqlite3.Row]:
    """Hard filters applied in SQL/Python BEFORE scoring: city, mutual gender interest, mutual age range."""
    my_interest = json.loads(me["interested_in"])
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM users WHERE id != ? AND city = ? AND answers != '{}'",
            (me["id"], me["city"])).fetchall()
    out = []
    for r in rows:
        if r["gender"] not in my_interest:
            continue
        if me["gender"] not in json.loads(r["interested_in"]):
            continue
        if me["min_age"] and r["age"] < me["min_age"]: continue
        if me["max_age"] and r["age"] > me["max_age"]: continue
        if r["min_age"] and me["age"] < r["min_age"]: continue
        if r["max_age"] and me["age"] > r["max_age"]: continue
        out.append(r)
    return out


# ---- sessions ----
def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with conn() as c:
        c.execute("INSERT INTO sessions (token,user_id) VALUES (?,?)", (token, user_id))
    return token


def user_from_token(token: str) -> Optional[sqlite3.Row]:
    with conn() as c:
        return c.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?",
            (token,)).fetchone()


# ---- likes / passes ----
def record_swipe(from_id: int, to_id: int, action: str) -> None:
    """Upsert: a user can change their mind (like -> pass or back)."""
    with conn() as c:
        c.execute(
            "INSERT INTO swipes (from_id,to_id,action) VALUES (?,?,?) "
            "ON CONFLICT(from_id,to_id) DO UPDATE SET action=excluded.action, "
            "created_at=CURRENT_TIMESTAMP", (from_id, to_id, action))


def swipe_sets(user_id: int) -> tuple[set, set]:
    """(ids I liked, ids I passed)"""
    with conn() as c:
        rows = c.execute("SELECT to_id, action FROM swipes WHERE from_id=?", (user_id,)).fetchall()
    return ({r["to_id"] for r in rows if r["action"] == "like"},
            {r["to_id"] for r in rows if r["action"] == "pass"})


def mutual_likes(user_id: int) -> list[sqlite3.Row]:
    """Users I liked who also liked me, newest match first. Includes matched_at."""
    with conn() as c:
        return c.execute(
            "SELECT u.*, MAX(a.created_at, b.created_at) AS matched_at "
            "FROM swipes a JOIN swipes b ON b.from_id=a.to_id AND b.to_id=a.from_id "
            "JOIN users u ON u.id=a.to_id "
            "WHERE a.from_id=? AND a.action='like' AND b.action='like' "
            "ORDER BY matched_at DESC", (user_id,)).fetchall()


def is_mutual(a: int, b: int) -> bool:
    with conn() as c:
        n = c.execute(
            "SELECT COUNT(*) FROM swipes WHERE action='like' AND "
            "((from_id=? AND to_id=?) OR (from_id=? AND to_id=?))", (a, b, b, a)).fetchone()[0]
    return n == 2


# ---- face data (biometric: encrypted embedding only) ----
def save_face(user_id: int, blob: bytes, model: str, consent_version: str) -> None:
    with conn() as c:
        c.execute(
            "INSERT INTO face_data (user_id,embedding,model,consent_version) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET embedding=excluded.embedding, model=excluded.model, "
            "consent_version=excluded.consent_version, consent_at=CURRENT_TIMESTAMP",
            (user_id, blob, model, consent_version))


def get_face(user_id: int) -> Optional[sqlite3.Row]:
    with conn() as c:
        return c.execute("SELECT * FROM face_data WHERE user_id=?", (user_id,)).fetchone()


def get_faces(user_ids: list) -> list:
    if not user_ids:
        return []
    marks = ",".join("?" * len(user_ids))
    with conn() as c:
        return c.execute(f"SELECT * FROM face_data WHERE user_id IN ({marks})", list(user_ids)).fetchall()


def delete_face(user_id: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM face_data WHERE user_id=?", (user_id,))


# ---- AI helper: consent, cache, daily usage ----
def set_ai_consent(user_id: int, enabled: bool) -> None:
    with conn() as c:
        c.execute("INSERT INTO ai_consent (user_id,enabled) VALUES (?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled, updated_at=CURRENT_TIMESTAMP",
                  (user_id, int(enabled)))
        if not enabled:   # turning it off also deletes anything the AI generated about this user's matches
            c.execute("DELETE FROM ai_cache WHERE user_id=?", (user_id,))


def get_ai_consent(user_id: int) -> bool:
    with conn() as c:
        row = c.execute("SELECT enabled FROM ai_consent WHERE user_id=?", (user_id,)).fetchone()
    return bool(row and row["enabled"])


def ai_cache_get(user_id: int, target_id: int, ctx_hash: str):
    with conn() as c:
        row = c.execute("SELECT payload FROM ai_cache WHERE user_id=? AND target_id=? AND ctx_hash=?",
                        (user_id, target_id, ctx_hash)).fetchone()
    return json.loads(row["payload"]) if row else None


def ai_cache_put(user_id: int, target_id: int, ctx_hash: str, payload: dict) -> None:
    with conn() as c:
        c.execute("INSERT INTO ai_cache (user_id,target_id,ctx_hash,payload) VALUES (?,?,?,?) "
                  "ON CONFLICT(user_id,target_id) DO UPDATE SET ctx_hash=excluded.ctx_hash, "
                  "payload=excluded.payload, created_at=CURRENT_TIMESTAMP",
                  (user_id, target_id, ctx_hash, json.dumps(payload)))


def ai_use_quota(user_id: int, day: str, limit: int) -> bool:
    """Consume one AI call for today. Returns False if the daily limit is already reached."""
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO ai_usage (user_id,day,n) VALUES (?,?,0)", (user_id, day))
        n = c.execute("SELECT n FROM ai_usage WHERE user_id=? AND day=?", (user_id, day)).fetchone()["n"]
        if n >= limit:
            return False
        c.execute("UPDATE ai_usage SET n=n+1 WHERE user_id=? AND day=?", (user_id, day))
        return True
