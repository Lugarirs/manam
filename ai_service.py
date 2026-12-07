"""
Business logic for Manam's opt-in AI match coach.

Enforces:
  - Explicit user opt-in consent (`db.get_ai_consent`)
  - Minimum answered questions before requesting coaching
  - Target candidate existence and basic eligibility
  - Per-user daily rate limit (`AI_DAILY_LIMIT`, default 20/day)
  - Caching of generated coaching per (user_id, target_id, is_mutual)
  - Zero PII sent to Gemini (only anonymous scores and anonymized value traits)
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional, Tuple

import ai_assistant
from compatibility import DIMENSION_LABELS, DIMENSIONS, QUESTIONS
import db
import service


DEFAULT_DAILY_LIMIT = 20

_lock = threading.Lock()
_memory_cache: Dict[Tuple[int, int, bool], Dict[str, Any]] = {}
_daily_counts: Dict[Tuple[int, str], int] = {}


class NotOptedIn(Exception):
    """Raised when the user has not enabled AI help."""


class LimitReached(Exception):
    """Raised when the user exceeds their daily AI coaching quota."""


def _daily_limit() -> int:
    raw = (os.environ.get("AI_DAILY_LIMIT") or "").strip()
    if not raw:
        return DEFAULT_DAILY_LIMIT
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_DAILY_LIMIT


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _min_answers() -> int:
    return int(getattr(service, "MIN_ANSWERS_TO_MATCH", 8))


def _check_and_increment_quota(user_id: int) -> None:
    limit = _daily_limit()
    today = _today_utc()
    with _lock:
        used = _daily_counts.get((user_id, today), 0)
        if used >= limit:
            raise LimitReached(
                f"You've reached today's limit of {limit} AI coach requests. Try again tomorrow."
            )
        _daily_counts[(user_id, today)] = used + 1


def clear_user_cache(user_id: int) -> None:
    """Clear in-memory cached AI coaching results for a user."""
    with _lock:
        stale = [k for k in _memory_cache if k[0] == user_id]
        for k in stale:
            _memory_cache.pop(k, None)


def _get_cached(user_id: int, target_id: int, is_mutual: bool) -> Optional[Dict[str, Any]]:
    if hasattr(db, "get_ai_cache"):
        cached = db.get_ai_cache(user_id, target_id)
        if isinstance(cached, dict) and bool(cached.get("is_mutual")) == is_mutual:
            return cached
    with _lock:
        return _memory_cache.get((user_id, target_id, is_mutual))


def _save_cached(user_id: int, target_id: int, is_mutual: bool, payload: Dict[str, Any]) -> None:
    if hasattr(db, "save_ai_cache"):
        db.save_ai_cache(user_id, target_id, payload)
    with _lock:
        _memory_cache[(user_id, target_id, is_mutual)] = payload


def _anonymize_answers(answers: Dict[str, Any], label: str) -> List[str]:
    """Convert raw answers into anonymous trait descriptions (no names, ages, or cities)."""
    q_by_id = {q.id: q for q in QUESTIONS}
    notes: List[str] = []
    for qid, val in answers.items():
        q = q_by_id.get(qid)
        if q is None:
            continue
        dim = DIMENSION_LABELS.get(q.dimension, q.dimension)
        if q.kind == "scale":
            notes.append(f"{label} [{dim}] {q.text}: {val}/5")
        else:
            notes.append(f"{label} [{dim}] {q.text}: {val}")
    return notes


def _compute_compatibility(
    user: sqlite3.Row,
    target: sqlite3.Row,
) -> Tuple[float, Dict[str, float], List[str], List[str]]:
    """Obtain pairwise compatibility metrics via service/compatibility helpers."""
    # 1. Check if ranked_matches already returns the Match object for target_id.
    if hasattr(service, "ranked_matches"):
        try:
            matches = service.ranked_matches(
                user,
                limit=500,
                min_score=0,
                include_dealbreakers=True,
                exclude_ids=set(),
            )
            for row, match in matches:
                if row["id"] == target["id"]:
                    return (
                        float(match.score),
                        dict(match.dimension_scores),
                        list(match.reasons),
                        list(match.friction),
                    )
        except Exception:
            pass

    # 2. Fallback: deterministic dimension-by-dimension comparison from saved answers.
    u_ans = json.loads(user["answers"] or "{}")
    t_ans = json.loads(target["answers"] or "{}")
    u_imp = json.loads(user["importance"] or "{}")

    q_by_id = {q.id: q for q in QUESTIONS}
    per_dim: Dict[str, List[float]] = {d: [] for d in DIMENSIONS}

    for qid, u_val in u_ans.items():
        if qid not in t_ans or qid not in q_by_id:
            continue
        q = q_by_id[qid]
        t_val = t_ans[qid]
        if q.kind == "scale" and isinstance(u_val, (int, float)) and isinstance(t_val, (int, float)):
            sim = max(0.0, 100.0 - (abs(float(u_val) - float(t_val)) / 4.0) * 100.0)
        else:
            sim = 100.0 if u_val == t_val else 35.0
        per_dim.setdefault(q.dimension, []).append(sim)

    dim_scores: Dict[str, float] = {}
    weighted_sum = 0.0
    total_weight = 0.0
    reasons: List[str] = []
    friction: List[str] = []

    for d in DIMENSIONS:
        vals = per_dim.get(d) or []
        if not vals:
            continue
        avg = round(sum(vals) / len(vals), 1)
        dim_scores[d] = avg
        w = float(u_imp.get(d, 2)) + 0.5
        weighted_sum += avg * w
        total_weight += w
        label = DIMENSION_LABELS.get(d, d)
        if avg >= 75:
            reasons.append(f"Strong alignment on {label.lower()}")
        elif avg < 50:
            friction.append(f"Different perspectives on {label.lower()}")

    overall = round(weighted_sum / total_weight, 1) if total_weight > 0 else 50.0
    return overall, dim_scores, reasons, friction


def coach(user: sqlite3.Row, target_id: int, refresh: bool = False) -> Dict[str, Any]:
    """Return AI compatibility summary, talking points, and (if mutual) icebreakers."""
    user_id = int(user["id"])
    if not db.get_ai_consent(user_id):
        raise NotOptedIn("Turn on AI help in settings before using the AI match coach.")

    if target_id == user_id:
        raise service.NotEligible("Cannot run AI match coach on your own profile.")

    user_answers = json.loads(user["answers"] or "{}")
    if len(user_answers) < _min_answers():
        raise service.ValidationError(
            f"Answer at least {_min_answers()} values questions before using the AI coach."
        )

    target = db.get_user(target_id)
    if target is None:
        raise service.NotEligible("That profile is no longer available.")

    target_answers = json.loads(target["answers"] or "{}")
    if len(target_answers) < _min_answers():
        raise service.ValidationError("This person hasn't answered enough values questions yet.")

    _, passed = db.swipe_sets(user_id)
    if target_id in passed:
        raise service.NotEligible("Cannot use AI match coach on a profile you passed on.")

    is_mutual = bool(db.is_mutual(user_id, target_id))

    if not refresh:
        cached = _get_cached(user_id, target_id, is_mutual)
        if cached is not None:
            return {**cached, "cached": True}

    _check_and_increment_quota(user_id)

    score, dim_scores, reasons, friction = _compute_compatibility(user, target)
    anon_traits = (
        _anonymize_answers(user_answers, "Person A")
        + _anonymize_answers(target_answers, "Person B")
    )

    generated = ai_assistant.coach_match(
        score=score,
        dimension_scores=dim_scores,
        reasons=reasons,
        friction=friction,
        is_mutual=is_mutual,
        anonymous_traits=anon_traits,
    )

    result = {
        "summary": generated["summary"],
        "talking_points": generated["talking_points"],
        "icebreakers": generated["icebreakers"] if is_mutual else [],
        "is_mutual": is_mutual,
        "cached": False,
    }
    _save_cached(user_id, target_id, is_mutual, result)
    return result