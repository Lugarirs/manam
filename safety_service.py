"""
Date safety tracker.

Flow: plan a date with a MUTUAL match -> pick trusted contacts -> tap START when you meet ->
check in / tap SAFE when done. If you do not check in by `alert_at` (expected end + grace), contacts are alerted.
SOS alerts immediately. Everything is time-injectable (`now=`) so it can be tested.

Limits you must tell users about: alerts only work while the server runs, and automatic delivery depends on the
notifier (email works if SMTP is set up; SMS needs a provider). The share link is the reliable manual fallback.
"""
from __future__ import annotations
import envfile  # noqa: F401
import json, os, re, secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import db
import notifier
import service

GRACE_MIN = int(os.environ.get("SAFETY_GRACE_MIN", "30"))
MAX_CONTACTS = 5
MAX_HOURS = 12
SHARE_LINK_HOURS = 48


class NotFound(LookupError):
    pass


class Gone(LookupError):
    pass


class BadState(ValueError):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def first_name(full: str) -> str:
    return (full or "").strip().split(" ")[0] or "Someone"


def tracker_link(token: str) -> str:
    base = os.environ.get("PUBLIC_APP_URL", "http://localhost:8501").rstrip("/")
    return f"{base}/?track={token}"


# ------------------------------------------------------------------ contacts
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE = re.compile(r"^\+?[0-9]{8,15}$")


def add_contact(user_id: int, name: str, email: Optional[str], phone: Optional[str]) -> dict:
    name, email = (name or "").strip(), (email or "").strip() or None
    phone = re.sub(r"[\s\-()]", "", phone or "") or None
    if not name or len(name) > 60:
        raise service.ValidationError("Enter the contact's name (up to 60 characters).")
    if not email and not phone:
        raise service.ValidationError("Add an email or a phone number for this contact.")
    if email and not _EMAIL.match(email):
        raise service.ValidationError("That email address doesn't look right.")
    if phone and not _PHONE.match(phone):
        raise service.ValidationError("Phone numbers should be 8-15 digits, optionally starting with +.")
    with db.conn() as c:
        if c.execute("SELECT COUNT(*) FROM trusted_contacts WHERE user_id=?", (user_id,)).fetchone()[0] >= MAX_CONTACTS:
            raise service.ValidationError(f"You can add up to {MAX_CONTACTS} trusted contacts.")
        cur = c.execute("INSERT INTO trusted_contacts (user_id,name,email,phone) VALUES (?,?,?,?)",
                        (user_id, name, email, phone))
        return {"id": cur.lastrowid, "name": name, "email": email, "phone": phone}


def list_contacts(user_id: int) -> List[dict]:
    with db.conn() as c:
        rows = c.execute("SELECT * FROM trusted_contacts WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
    return [{"id": r["id"], "name": r["name"], "email": r["email"], "phone": r["phone"]} for r in rows]


def delete_contact(user_id: int, contact_id: int) -> None:
    with db.conn() as c:
        if c.execute("DELETE FROM trusted_contacts WHERE id=? AND user_id=?", (contact_id, user_id)).rowcount == 0:
            raise NotFound("Contact not found")


# ------------------------------------------------------------------ dates
def _view(r, with_token=True) -> dict:
    out = {"id": r["id"], "match_id": r["match_id"], "place": r["place"], "starts_at": r["starts_at"],
           "expected_end": r["expected_end"], "status": r["status"], "alert_at": r["alert_at"],
           "last_checkin_at": r["last_checkin_at"], "contact_ids": json.loads(r["contact_ids"])}
    if with_token:
        out["tracker_link"] = tracker_link(r["share_token"])
    return out


def _get(user_id: int, date_id: int):
    with db.conn() as c:
        r = c.execute("SELECT * FROM safe_dates WHERE id=? AND user_id=?", (date_id, user_id)).fetchone()
    if r is None:
        raise NotFound("Date not found")
    return r


def create_date(user_row, match_id: int, place: str, starts_at: datetime, expected_end: datetime,
                contact_ids: List[int], now: Optional[datetime] = None) -> dict:
    now = now or utcnow()
    starts_at, expected_end = as_utc(starts_at), as_utc(expected_end)
    place = (place or "").strip()
    if not db.is_mutual(user_row["id"], match_id):
        raise service.NotEligible("You can only plan a date with someone you matched with.")
    if not place or len(place) > 120:
        raise service.ValidationError("Enter where you are meeting (up to 120 characters).")
    if expected_end <= starts_at:
        raise service.ValidationError("The end time must be after the start time.")
    if expected_end - starts_at > timedelta(hours=MAX_HOURS):
        raise service.ValidationError(f"A date can be at most {MAX_HOURS} hours.")
    if starts_at < now - timedelta(hours=1) or starts_at > now + timedelta(days=30):
        raise service.ValidationError("Pick a start time within the next 30 days.")
    mine = {c["id"] for c in list_contacts(user_row["id"])}
    if not set(contact_ids) <= mine:
        raise service.ValidationError("One of the selected contacts is not yours.")
    with db.conn() as c:
        open_n = c.execute("SELECT COUNT(*) FROM safe_dates WHERE user_id=? AND status IN ('planned','active')",
                           (user_row["id"],)).fetchone()[0]
        if open_n >= 10:
            raise service.ValidationError("You have too many open dates. Cancel or finish some first.")
        cur = c.execute(
            "INSERT INTO safe_dates (user_id,match_id,place,starts_at,expected_end,share_token,contact_ids) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_row["id"], match_id, place, iso(starts_at), iso(expected_end),
             secrets.token_urlsafe(16), json.dumps(sorted(set(contact_ids)))))
        r = c.execute("SELECT * FROM safe_dates WHERE id=?", (cur.lastrowid,)).fetchone()
    return _view(r)


def list_dates(user_id: int, limit: int = 20) -> List[dict]:
    with db.conn() as c:
        rows = c.execute("SELECT * FROM safe_dates WHERE user_id=? ORDER BY starts_at DESC LIMIT ?",
                         (user_id, limit)).fetchall()
    out = []
    for r in rows:
        v = _view(r)
        m = db.get_user(r["match_id"])
        v["match_first_name"] = first_name(m["name"]) if m else "your match"
        out.append(v)
    return out


def _update(date_id, **fields):
    sets = ", ".join(f"{k}=?" for k in fields)
    with db.conn() as c:
        c.execute(f"UPDATE safe_dates SET {sets} WHERE id=?", (*fields.values(), date_id))
        return c.execute("SELECT * FROM safe_dates WHERE id=?", (date_id,)).fetchone()


def _row(date_id: int):
    with db.conn() as c:
        return c.execute("SELECT * FROM safe_dates WHERE id=?", (date_id,)).fetchone()


def start(user_row, date_id: int, now: Optional[datetime] = None) -> dict:
    now = now or utcnow()
    r = _get(user_row["id"], date_id)
    if r["status"] != "planned":
        raise BadState("Only a planned date can be started.")
    alert_at = parse(r["expected_end"]) + timedelta(minutes=GRACE_MIN)
    return _view(_update(date_id, status="active", alert_at=iso(alert_at), last_checkin_at=iso(now)))


def checkin(user_row, date_id: int, extend_minutes: int = 30, now: Optional[datetime] = None) -> dict:
    now = now or utcnow()
    r = _get(user_row["id"], date_id)
    if r["status"] != "active":
        raise BadState("You can only check in during an active date.")
    if not 15 <= extend_minutes <= 240:
        raise service.ValidationError("Extend by 15 to 240 minutes.")
    floor = parse(r["expected_end"]) + timedelta(minutes=GRACE_MIN)
    alert_at = max(floor, now + timedelta(minutes=extend_minutes))
    return _view(_update(date_id, alert_at=iso(alert_at), last_checkin_at=iso(now)))


def _message(r, user_row, reason: str) -> tuple:
    m = db.get_user(r["match_id"])
    who, other = first_name(user_row["name"]), first_name(m["name"]) if m else "a match"
    subject = f"Safety alert: {who} needs a check-in"
    body = (f"{who} shared a date with you through {os.environ.get('APP_NAME', 'Manam')}.\n\n"
            f"Reason for this alert: {reason}\n"
            f"Meeting: {other} at {r['place']}\n"
            f"Planned time (UTC): {r['starts_at']} to {r['expected_end']}\n"
            f"Live status: {tracker_link(r['share_token'])}\n\n"
            f"Please try to reach {who} now. If you cannot, or you are worried, call the emergency number 112.")
    return subject, body


def _notify(r, user_row, reason: str) -> list:
    subject, body = _message(r, user_row, reason)
    results = []
    for cid in json.loads(r["contact_ids"]):
        with db.conn() as c:
            contact = c.execute("SELECT * FROM trusted_contacts WHERE id=?", (cid,)).fetchone()
        if contact:
            results.append({"contact": contact["name"], "deliveries": notifier.send(user_row["id"], contact, subject, body)})
    return results


def _claim_alert(date_id: int, now: datetime, allowed_status: tuple) -> bool:
    """Atomically flip to 'alert' exactly once (safe with several server processes)."""
    marks = ",".join("?" * len(allowed_status))
    with db.conn() as c:
        return c.execute(f"UPDATE safe_dates SET status='alert', alerted_at=? WHERE id=? AND alerted_at IS NULL "
                         f"AND status IN ({marks})", (iso(now), date_id, *allowed_status)).rowcount == 1


def sos(user_row, date_id: int, now: Optional[datetime] = None) -> dict:
    now = now or utcnow()
    r = _get(user_row["id"], date_id)
    if not _claim_alert(date_id, now, ("planned", "active")):
        raise BadState("An alert has already been sent for this date, or the date has ended.")
    r = _row(date_id)
    return {**_view(r), "notified": _notify(r, user_row, "SOS button pressed")}


def mark_safe(user_row, date_id: int, now: Optional[datetime] = None) -> dict:
    now = now or utcnow()
    r = _get(user_row["id"], date_id)
    if r["status"] not in ("planned", "active", "alert"):
        raise BadState("This date has already ended.")
    was_alert = r["status"] == "alert"
    r = _update(date_id, status="safe", last_checkin_at=iso(now))
    out = _view(r)
    if was_alert:   # contacts were alerted: tell them it's fine
        subject = f"All clear: {first_name(user_row['name'])} is safe"
        body = f"{first_name(user_row['name'])} has marked their date as safe. Thank you for being there."
        for cid in json.loads(r["contact_ids"]):
            with db.conn() as c:
                contact = c.execute("SELECT * FROM trusted_contacts WHERE id=?", (cid,)).fetchone()
            if contact:
                notifier.send(user_row["id"], contact, subject, body)
    return out


def cancel(user_row, date_id: int) -> dict:
    r = _get(user_row["id"], date_id)
    if r["status"] not in ("planned", "active"):
        raise BadState("Only planned or active dates can be cancelled.")
    return _view(_update(date_id, status="cancelled"))


def tick(now: Optional[datetime] = None) -> int:
    """Alert for overdue active dates. Run every minute by the worker. Returns number of alerts raised."""
    now = now or utcnow()
    with db.conn() as c:
        due = c.execute("SELECT * FROM safe_dates WHERE status='active' AND alerted_at IS NULL AND alert_at<=?",
                        (iso(now),)).fetchall()
    n = 0
    for r in due:
        if _claim_alert(r["id"], now, ("active",)):
            fresh = _row(r["id"])
            _notify(fresh, db.get_user(r["user_id"]), "No check-in was received by the agreed time")
            n += 1
    return n


def share_view(token: str, now: Optional[datetime] = None) -> dict:
    """Public, read-only. Shows first names only. No ids, no contact details."""
    now = now or utcnow()
    with db.conn() as c:
        r = c.execute("SELECT * FROM safe_dates WHERE share_token=?", (token,)).fetchone()
    if r is None:
        raise NotFound("This tracker link is not valid.")
    if now > parse(r["expected_end"]) + timedelta(hours=SHARE_LINK_HOURS):
        raise Gone("This tracker link has expired.")
    u, m = db.get_user(r["user_id"]), db.get_user(r["match_id"])
    overdue = r["status"] == "active" and r["alert_at"] is not None and now > parse(r["alert_at"])
    return {"first_name": first_name(u["name"]), "meeting_first_name": first_name(m["name"]) if m else "a match",
            "place": r["place"], "starts_at": r["starts_at"], "expected_end": r["expected_end"],
            "status": r["status"], "overdue": overdue, "last_checkin_at": r["last_checkin_at"]}


EMERGENCY = {"112": "National emergency number", "100": "Police", "1091": "Women helpline", "181": "Women helpline (Mahila)"}
TIPS = [
    "Meet in a busy public place for the first few dates. Use your own transport.",
    "Do a video call first, and trust your gut if something feels off.",
    "Tell a friend who, where and when. Add them as a trusted contact and share your tracker link.",
    "Don't share your home address, workplace or financial details early on.",
    "Keep your phone charged and your drink with you at all times.",
    "Plan an exit: you can leave at any time, for any reason.",
    "Press START when you meet and SAFE when you're home. Missing the check-in alerts your contacts.",
]
