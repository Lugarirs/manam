"""Framework-independent business logic (easy to unit test without FastAPI)."""
from __future__ import annotations
import json
from compatibility import (QUESTIONS, Q_BY_ID, DIMENSIONS, UserProfile,
                           compatibility)
import db
import face_service

MIN_ANSWERS_TO_MATCH = 8


class ValidationError(ValueError):
    pass


def validate_answers(answers: dict) -> dict:
    clean = {}
    for qid, val in answers.items():
        q = Q_BY_ID.get(qid)
        if q is None:
            raise ValidationError(f"Unknown question id: {qid}")
        if q.kind == "scale":
            if not isinstance(val, int) or isinstance(val, bool) or not 1 <= val <= 5:
                raise ValidationError(f"{qid}: expected integer 1-5")
        else:
            if val not in q.options:
                raise ValidationError(f"{qid}: must be one of {q.options}")
        clean[qid] = val
    return clean


def validate_importance(importance: dict) -> dict:
    for dim, val in importance.items():
        if dim not in DIMENSIONS:
            raise ValidationError(f"Unknown dimension: {dim}")
        if not isinstance(val, int) or isinstance(val, bool) or not 0 <= val <= 3:
            raise ValidationError(f"{dim}: importance must be integer 0-3")
    return importance


def to_profile(row) -> UserProfile:
    return UserProfile(str(row["id"]), json.loads(row["answers"]),
                       json.loads(row["importance"]))


def ranked_matches(me_row, limit: int = 10, min_score: float = 0.0,
                   include_dealbreakers: bool = False, exclude_ids=frozenset()):
    me = to_profile(me_row)
    if len(me.answers) < MIN_ANSWERS_TO_MATCH:
        raise ValidationError(
            f"Answer at least {MIN_ANSWERS_TO_MATCH} questions to get matches "
            f"(you have {len(me.answers)}).")
    results = []
    cands = [r for r in db.candidates_for(me_row) if r["id"] not in exclude_ids]
    # Resemblance exists only when BOTH users opted in. It is a small tie-breaker, never a filter.
    rmap = face_service.resemblance_map(me_row["id"], [r["id"] for r in cands])
    for row in cands:
        cand = to_profile(row)
        if len(cand.answers) < MIN_ANSWERS_TO_MATCH:
            continue
        res = compatibility(me, cand)
        if row["id"] in rmap:
            rband, ridx = rmap[row["id"]]
            res.resemblance = rband
            res.score = min(100.0, round(res.score + face_service.WEIGHT * 100 * ridx, 1))
            if rband:
                res.reasons.append(f"Your faces share a {rband} resemblance")
        if res.dealbreaker and not include_dealbreakers:
            continue
        if res.score < min_score:
            continue
        results.append((row, res))
    results.sort(key=lambda x: x[1].score, reverse=True)
    return results[:limit]


class NotEligible(ValueError):
    pass


def swipe(me_row, target_id: int, action: str) -> bool:
    """Record like/pass. Only people who pass the hard filters can be swiped on.
    Returns True if this like created a mutual match."""
    if action not in ("like", "pass"):
        raise ValidationError("action must be 'like' or 'pass'")
    if target_id == me_row["id"]:
        raise NotEligible("You cannot swipe on yourself")
    eligible = {r["id"] for r in db.candidates_for(me_row)}
    if target_id not in eligible:
        raise NotEligible("This profile is not available to you")
    db.record_swipe(me_row["id"], target_id, action)
    return action == "like" and db.is_mutual(me_row["id"], target_id)


def connections(me_row):
    """Mutual matches with compatibility results."""
    me = to_profile(me_row)
    out = []
    for row in db.mutual_likes(me_row["id"]):
        out.append((row, compatibility(me, to_profile(row))))
    return out
