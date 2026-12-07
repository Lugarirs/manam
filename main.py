"""
FastAPI backend — MVP.
Run:  uvicorn main:app --reload
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

try:
    import envfile  # noqa: F401  (loads .env locally if present; safely skipped on Render)
except ImportError:
    pass

import json
import logging
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Union

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field

import ai_assistant
import ai_service
import db
import face
import face_service
import notifier
import safety_service
import service
import venues
from compatibility import DIMENSION_LABELS, DIMENSIONS, QUESTIONS

try:
    import manam_agent
except ImportError:
    manam_agent = None  # Optional Google ADK concierge; app still runs without it

app = FastAPI(title="Values-based Dating App API", version="0.2.0")

_cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
bearer = HTTPBearer(auto_error=False)

_worker_started = False

DEMO_PROFILES = [
    ("kayalvizhi@example.com", "Kayalvizhi", 26, "female", ["male"], "Chennai",
     {"fam_1": 4, "fam_2": "yes", "fam_3": "flexible", "fin_1": 4, "fin_2": 4, "fin_3": 3,
      "life_1": 2, "life_2": 4, "life_3": "vegetarian", "life_4": 2, "bel_1": 3, "bel_2": 4,
      "amb_1": 4, "amb_2": 3, "com_1": 4, "com_2": 3, "com_3": 4}),
    ("vetri@example.com", "Vetri", 28, "male", ["female"], "Chennai",
     {"fam_1": 4, "fam_2": "yes", "fam_3": "flexible", "fin_1": 4, "fin_2": 4, "fin_3": 3,
      "life_1": 2, "life_2": 4, "life_3": "vegetarian", "life_4": 2, "bel_1": 3, "bel_2": 4,
      "amb_1": 4, "amb_2": 3, "com_1": 4, "com_2": 3, "com_3": 4}),
    ("ananya@example.com", "Ananya", 24, "female", ["male", "non-binary"], "Chennai",
     {"fam_1": 3, "fam_2": "maybe", "fam_3": "nuclear", "fin_1": 3, "fin_2": 3, "fin_3": 4,
      "life_1": 4, "life_2": 5, "life_3": "eggetarian", "life_4": 3, "bel_1": 2, "bel_2": 5,
      "amb_1": 5, "amb_2": 4, "com_1": 5, "com_2": 2, "com_3": 5}),
    ("karthik@example.com", "Karthik", 27, "male", ["female", "non-binary"], "Chennai",
     {"fam_1": 3, "fam_2": "maybe", "fam_3": "nuclear", "fin_1": 4, "fin_2": 3, "fin_3": 4,
      "life_1": 4, "life_2": 4, "life_3": "non-vegetarian", "life_4": 3, "bel_1": 2, "bel_2": 5,
      "amb_1": 5, "amb_2": 4, "com_1": 4, "com_2": 3, "com_3": 4}),
    ("meera@example.com", "Meera", 25, "female", ["male"], "Chennai",
     {"fam_1": 5, "fam_2": "yes", "fam_3": "joint family", "fin_1": 5, "fin_2": 5, "fin_3": 2,
      "life_1": 2, "life_2": 3, "life_3": "vegetarian", "life_4": 1, "bel_1": 4, "bel_2": 3,
      "amb_1": 3, "amb_2": 2, "com_1": 4, "com_2": 2, "com_3": 5}),
    ("arvind@example.com", "Arvind", 29, "male", ["female"], "Chennai",
     {"fam_1": 5, "fam_2": "yes", "fam_3": "flexible", "fin_1": 5, "fin_2": 4, "fin_3": 2,
      "life_1": 2, "life_2": 3, "life_3": "vegetarian", "life_4": 1, "bel_1": 4, "bel_2": 3,
      "amb_1": 3, "amb_2": 3, "com_1": 4, "com_2": 2, "com_3": 4}),
    ("divya@example.com", "Divya", 23, "female", ["male", "female", "non-binary"], "Chennai",
     {"fam_1": 3, "fam_2": "maybe", "fam_3": "nuclear", "fin_1": 3, "fin_2": 3, "fin_3": 4,
      "life_1": 3, "life_2": 4, "life_3": "vegan", "life_4": 3, "bel_1": 2, "bel_2": 5,
      "amb_1": 4, "amb_2": 4, "com_1": 4, "com_2": 3, "com_3": 4}),
    ("siddharth@example.com", "Siddharth", 25, "male", ["female", "male", "non-binary"], "Chennai",
     {"fam_1": 3, "fam_2": "maybe", "fam_3": "nuclear", "fin_1": 3, "fin_2": 3, "fin_3": 4,
      "life_1": 3, "life_2": 4, "life_3": "non-vegetarian", "life_4": 3, "bel_1": 2, "bel_2": 5,
      "amb_1": 4, "amb_2": 4, "com_1": 4, "com_2": 3, "com_3": 4}),
]


def _adk_ready() -> bool:
    return bool(manam_agent is not None and manam_agent.is_available())


def _ensure_demo_users(extra_city: Optional[str] = None) -> int:
    """Populate demo profiles if missing so Discover always has candidates."""
    created = 0
    default_imp = {d: 2 for d in DIMENSIONS}
    for email, name, age, gender, interested, city, ans in DEMO_PROFILES:
        if db.get_user_by_email(email) is None:
            uid = db.create_user(
                email, "password123", name, age, gender, interested, city, 18, 60
            )
            db.save_answers(uid, ans, default_imp)
            created += 1

    # Also seed 3 broad-preference demo profiles in the caller's city if they registered outside Chennai
    if extra_city and extra_city.strip().title() != "Chennai":
        clean_city = extra_city.strip().title()
        slug = re.sub(r"[^a-z0-9]", "", clean_city.lower()) or "local"
        local_profiles = [
            (f"kavya.{slug}@example.com", "Kavya", 25, "female"),
            (f"rohan.{slug}@example.com", "Rohan", 27, "male"),
            (f"sam.{slug}@example.com", "Sam", 26, "non-binary"),
        ]
        sample_ans = DEMO_PROFILES[0][6]
        for email, name, age, gender in local_profiles:
            if db.get_user_by_email(email) is None:
                uid = db.create_user(
                    email,
                    "password123",
                    name,
                    age,
                    gender,
                    ["female", "male", "non-binary"],
                    clean_city,
                    18,
                    80,
                )
                db.save_answers(uid, sample_ans, default_imp)
                created += 1

    return created


def _safety_loop():
    log = logging.getLogger("safety")
    while True:
        try:
            n = safety_service.tick()
            if n:
                log.warning("Raised %d safety alert(s)", n)
        except Exception:
            log.exception("safety tick failed")
        time.sleep(60)


@app.on_event("startup")
def _startup():
    global _worker_started
    db.init_db()
    if os.environ.get("AUTO_SEED", "1") == "1":
        try:
            _ensure_demo_users()
        except Exception:
            logging.getLogger("startup").exception("Auto-seed failed")

    if os.environ.get("SAFETY_WORKER", "1") != "0" and not _worker_started:
        _worker_started = True
        threading.Thread(target=_safety_loop, daemon=True, name="safety-worker").start()


# ------------------------------------------------------------------ schemas
class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=60)
    age: int = Field(ge=18, le=80)
    gender: str
    interested_in: List[str] = Field(min_length=1)
    city: str = Field(min_length=1, max_length=60)
    min_age: Optional[int] = Field(default=None, ge=18, le=80)
    max_age: Optional[int] = Field(default=None, ge=18, le=80)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    token: str
    user_id: int


class AnswersIn(BaseModel):
    answers: Dict[str, Union[int, str]]
    importance: Dict[str, int] = {}


class MatchOut(BaseModel):
    user_id: int
    name: str
    age: int
    city: str
    score: float
    dimension_scores: Dict[str, float]
    reasons: List[str]
    friction: List[str]
    dealbreaker: bool
    liked: bool = False
    resemblance: Optional[str] = None  # "subtle" | "notable" | null (both users must opt in)


class SwipeIn(BaseModel):
    action: str  # "like" | "pass"


class ConnectionOut(BaseModel):
    user_id: int
    name: str
    age: int
    city: str
    score: float
    reasons: List[str]
    matched_at: str


# ------------------------------------------------------------------ auth
def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> sqlite3.Row:
    if creds is None:
        raise HTTPException(401, "Missing bearer token")
    user = db.user_from_token(creds.credentials)
    if user is None:
        raise HTTPException(401, "Invalid token")
    return user


# ------------------------------------------------------------------ endpoints
@app.post("/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn):
    if body.min_age and body.max_age and body.min_age > body.max_age:
        raise HTTPException(422, "min_age cannot exceed max_age")
    try:
        uid = db.create_user(
            body.email,
            body.password,
            body.name.strip(),
            body.age,
            body.gender.lower(),
            [g.lower() for g in body.interested_in],
            body.city.strip().title(),
            body.min_age,
            body.max_age,
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Email already registered")
    return TokenOut(token=db.create_session(uid), user_id=uid)


@app.post("/login", response_model=TokenOut)
def login(body: LoginIn):
    row = db.get_user_by_email(body.email)
    if row is None or not db.verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    return TokenOut(token=db.create_session(row["id"]), user_id=row["id"])


@app.post("/demo/seed")
def demo_seed(reset_my_swipes: bool = False, user: sqlite3.Row = Depends(current_user)):
    """Ensure demo profiles exist in the DB (and optionally clear the caller's past swipes)."""
    created = _ensure_demo_users(extra_city=user["city"])
    if reset_my_swipes:
        try:
            with db.conn() as c:
                cols = [r[1] for r in c.execute("PRAGMA table_info(swipes)").fetchall()]
                actor_col = next(
                    (col for col in cols if col in ("user_id", "swiper_id", "from_id", "liker_id", "actor_id")),
                    None,
                )
                if actor_col:
                    c.execute(f"DELETE FROM swipes WHERE {actor_col} = ?", (user["id"],))
        except Exception:
            logging.getLogger("demo").exception("Could not reset swipes")
    return {"created": created}


@app.get("/questions")
def questions():
    """Questionnaire definition for the frontend to render."""
    return {
        "dimensions": [{"id": d, "label": DIMENSION_LABELS[d]} for d in DIMENSIONS],
        "questions": [
            {
                "id": q.id,
                "dimension": q.dimension,
                "text": q.text,
                "kind": q.kind,
                "options": q.options,
            }
            for q in QUESTIONS
        ],
    }


@app.put("/me/answers")
def submit_answers(body: AnswersIn, user: sqlite3.Row = Depends(current_user)):
    """Merges new answers into existing ones, so the questionnaire can be filled in steps."""
    try:
        new_answers = service.validate_answers(body.answers)
        new_importance = service.validate_importance(body.importance)
    except service.ValidationError as e:
        raise HTTPException(422, str(e))
    answers = {**json.loads(user["answers"]), **new_answers}
    importance = {**json.loads(user["importance"]), **new_importance}
    db.save_answers(user["id"], answers, importance)
    return {
        "answered": len(answers),
        "total": len(QUESTIONS),
        "ready_for_matching": len(answers) >= service.MIN_ANSWERS_TO_MATCH,
    }


@app.get("/me")
def me(user: sqlite3.Row = Depends(current_user)):
    answers = json.loads(user["answers"])
    return {
        "id": user["id"],
        "name": user["name"],
        "age": user["age"],
        "gender": user["gender"],
        "city": user["city"],
        "answered": len(answers),
        "total": len(QUESTIONS),
        "answers": answers,
        "ai_available": ai_assistant.is_configured(),
        "adk_available": _adk_ready(),
        "ai_opt_in": db.get_ai_consent(user["id"]),
        "importance": json.loads(user["importance"]),
    }


@app.get("/matches", response_model=List[MatchOut])
def matches(
    limit: int = Query(10, ge=1, le=50),
    min_score: float = Query(0, ge=0, le=100),
    include_dealbreakers: bool = False,
    user: sqlite3.Row = Depends(current_user),
):
    """Feed of ranked candidates. Hides people you passed on and people you already matched with."""
    liked, passed = db.swipe_sets(user["id"])
    matched = {r["id"] for r in db.mutual_likes(user["id"])}
    try:
        results = service.ranked_matches(
            user, limit, min_score, include_dealbreakers, exclude_ids=passed | matched
        )
    except service.ValidationError as e:
        raise HTTPException(400, str(e))
    return [
        MatchOut(
            user_id=r["id"],
            name=r["name"],
            age=r["age"],
            city=r["city"],
            score=m.score,
            dimension_scores=m.dimension_scores,
            reasons=m.reasons,
            friction=m.friction,
            dealbreaker=m.dealbreaker,
            liked=r["id"] in liked,
            resemblance=m.resemblance,
        )
        for r, m in results
    ]


@app.post("/swipes/{target_id}")
def swipe(target_id: int, body: SwipeIn, user: sqlite3.Row = Depends(current_user)):
    """Like or pass on someone. Response says whether it created a mutual match."""
    try:
        matched = service.swipe(user, target_id, body.action)
    except service.ValidationError as e:
        raise HTTPException(422, str(e))
    except service.NotEligible as e:
        raise HTTPException(403, str(e))
    return {"action": body.action, "matched": matched}


@app.get("/connections", response_model=List[ConnectionOut])
def connections(user: sqlite3.Row = Depends(current_user)):
    """People who liked you back."""
    return [
        ConnectionOut(
            user_id=r["id"],
            name=r["name"],
            age=r["age"],
            city=r["city"],
            score=m.score,
            reasons=m.reasons,
            matched_at=r["matched_at"],
        )
        for r, m in service.connections(user)
    ]


# ------------------------------------------------------------------ face resemblance (opt-in, biometric)
@app.get("/me/face")
def face_status(user: sqlite3.Row = Depends(current_user)):
    return face_service.status(user["id"])


@app.post("/me/face")
def face_enroll(
    photo: UploadFile = File(...),
    consent: bool = Form(False),
    user: sqlite3.Row = Depends(current_user),
):
    """Opt in to face-resemblance. The photo is analysed in memory and discarded; only an encrypted
    embedding is kept. Requires explicit consent."""
    data = photo.file.read(face.MAX_IMAGE_BYTES + 1)
    try:
        return face_service.enroll(user["id"], data, consent)
    except face_service.ConsentRequired as e:
        raise HTTPException(400, str(e))
    except face.FaceError as e:
        raise HTTPException(422, str(e))
    except face.ModelUnavailable as e:
        raise HTTPException(503, str(e))


@app.delete("/me/face")
def face_delete(user: sqlite3.Row = Depends(current_user)):
    """Withdraw consent: permanently deletes your face data."""
    face_service.delete(user["id"])
    return {"deleted": True}


# ------------------------------------------------------------------ AI match coach & ADK concierge (opt-in)
log = logging.getLogger("ai")


class AIConsentIn(BaseModel):
    enabled: bool


class AgentChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1200)
    session_id: str = Field(default="default", min_length=1, max_length=64)


@app.get("/me/ai")
def ai_status(user: sqlite3.Row = Depends(current_user)):
    return {
        "available": ai_assistant.is_configured(),
        "adk_available": _adk_ready(),
        "enabled": db.get_ai_consent(user["id"]),
    }


@app.put("/me/ai")
def ai_set(body: AIConsentIn, user: sqlite3.Row = Depends(current_user)):
    """Opt in/out. Turning it off also deletes saved AI results for your matches."""
    db.set_ai_consent(user["id"], body.enabled)
    return {
        "available": ai_assistant.is_configured(),
        "adk_available": _adk_ready(),
        "enabled": body.enabled,
    }


@app.get("/ai/coach/{target_id}")
def ai_coach(target_id: int, refresh: bool = False, user: sqlite3.Row = Depends(current_user)):
    """Summary + talking points for a candidate; conversation starters too if you matched mutually."""
    if not ai_assistant.is_configured():
        raise HTTPException(503, "The AI helper is not set up on this server.")
    try:
        return ai_service.coach(user, target_id, refresh)
    except ai_service.NotOptedIn as e:
        raise HTTPException(403, str(e))
    except service.NotEligible as e:
        raise HTTPException(403, str(e))
    except service.ValidationError as e:
        raise HTTPException(400, str(e))
    except ai_service.LimitReached as e:
        raise HTTPException(429, str(e))
    except ai_assistant.AIError as e:
        log.warning("AI error: %s", e.detail)  # technical detail stays in server logs
        raise HTTPException(502, e.user_message)


@app.post("/ai/chat")
async def ai_chat(body: AgentChatIn, user: sqlite3.Row = Depends(current_user)):
    """Multi-turn ADK concierge: values onboarding via chat, date planning, and friction coaching."""
    if not _adk_ready():
        raise HTTPException(503, "The ADK AI concierge is not set up on this server.")
    if not db.get_ai_consent(user["id"]):
        raise HTTPException(403, "Turn on AI help in settings first.")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    daily_limit = int(os.environ.get("AI_CHAT_DAILY_LIMIT", "40"))
    if not db.ai_use_quota(user["id"], f"chat:{today}", daily_limit):
        raise HTTPException(429, f"You've reached today's limit of {daily_limit} concierge messages.")
    try:
        reply = await manam_agent.chat(user["id"], body.session_id, body.message)
        return {"reply": reply, "session_id": body.session_id}
    except Exception as exc:
        log.exception("ADK concierge error")
        raise HTTPException(502, "The AI concierge ran into a temporary error. Please try again.") from exc


# ------------------------------------------------------------------ date & event suggestions
@app.get("/suggestions")
def suggestions(
    match_id: Optional[int] = None,
    limit: int = Query(6, ge=1, le=12),
    user: sqlite3.Row = Depends(current_user),
):
    """Date ideas for you, or for you + a MUTUAL match (their answers are only used to rank; never shown)."""
    answers = [json.loads(user["answers"])]
    if match_id is not None:
        if not db.is_mutual(user["id"], match_id):
            raise HTTPException(403, "Date ideas for two are only available for mutual matches.")
        answers.append(json.loads(db.get_user(match_id)["answers"]))
    out = venues.suggest(answers, user["city"], datetime.now(timezone.utc).month, limit)
    out["for_pair"] = match_id is not None
    return out


# ------------------------------------------------------------------ dating safety tracker
class ContactIn(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None


class DateIn(BaseModel):
    match_id: int
    place: str
    starts_at: datetime
    expected_end: datetime
    contact_ids: List[int] = []


class CheckinIn(BaseModel):
    extend_minutes: int = 30


def _safety_call(fn, *a, **k):
    try:
        return fn(*a, **k)
    except service.ValidationError as e:
        raise HTTPException(422, str(e))
    except service.NotEligible as e:
        raise HTTPException(403, str(e))
    except safety_service.NotFound as e:
        raise HTTPException(404, str(e))
    except safety_service.BadState as e:
        raise HTTPException(409, str(e))


@app.get("/safety/info")
def safety_info(user: sqlite3.Row = Depends(current_user)):
    return {
        "email_delivery": notifier.email_configured(),
        "sms_delivery": notifier.sms_configured(),
        "grace_minutes": safety_service.GRACE_MIN,
        "emergency": safety_service.EMERGENCY,
        "tips": safety_service.TIPS,
        "worker_running": _worker_started,
    }


@app.get("/safety/contacts")
def contacts_list(user: sqlite3.Row = Depends(current_user)):
    return safety_service.list_contacts(user["id"])


@app.post("/safety/contacts", status_code=201)
def contacts_add(body: ContactIn, user: sqlite3.Row = Depends(current_user)):
    return _safety_call(safety_service.add_contact, user["id"], body.name, body.email, body.phone)


@app.delete("/safety/contacts/{contact_id}")
def contacts_delete(contact_id: int, user: sqlite3.Row = Depends(current_user)):
    _safety_call(safety_service.delete_contact, user["id"], contact_id)
    return {"deleted": True}


@app.get("/safety/dates")
def dates_list(user: sqlite3.Row = Depends(current_user)):
    return safety_service.list_dates(user["id"])


@app.post("/safety/dates", status_code=201)
def dates_create(body: DateIn, user: sqlite3.Row = Depends(current_user)):
    return _safety_call(
        safety_service.create_date,
        user,
        body.match_id,
        body.place,
        body.starts_at,
        body.expected_end,
        body.contact_ids,
    )


@app.post("/safety/dates/{date_id}/start")
def dates_start(date_id: int, user: sqlite3.Row = Depends(current_user)):
    return _safety_call(safety_service.start, user, date_id)


@app.post("/safety/dates/{date_id}/checkin")
def dates_checkin(
    date_id: int, body: CheckinIn = CheckinIn(), user: sqlite3.Row = Depends(current_user)
):
    return _safety_call(safety_service.checkin, user, date_id, body.extend_minutes)


@app.post("/safety/dates/{date_id}/safe")
def dates_safe(date_id: int, user: sqlite3.Row = Depends(current_user)):
    return _safety_call(safety_service.mark_safe, user, date_id)


@app.post("/safety/dates/{date_id}/sos")
def dates_sos(date_id: int, user: sqlite3.Row = Depends(current_user)):
    return _safety_call(safety_service.sos, user, date_id)


@app.post("/safety/dates/{date_id}/cancel")
def dates_cancel(date_id: int, user: sqlite3.Row = Depends(current_user)):
    return _safety_call(safety_service.cancel, user, date_id)


@app.get("/safety/share/{token}")
def safety_share(token: str):
    """PUBLIC read-only tracker for trusted contacts. First names only."""
    try:
        return safety_service.share_view(token)
    except safety_service.NotFound as e:
        raise HTTPException(404, str(e))
    except safety_service.Gone as e:
        raise HTTPException(410, str(e))
