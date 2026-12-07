"""
Compatibility engine for the dating app (MVP step 1).

Design:
- Questions are grouped into dimensions (family, finances, lifestyle, ...).
- Each question is one of:
    scale   -> 1..5 answer, similarity = 1 - |a-b|/4
    choice  -> categorical, similarity = 1 if same else 0 (optional partial-credit map)
- Each user also says how IMPORTANT each dimension is to them (0..3).
  Match score is computed from both sides' importance weights, so it is symmetric.
- "Deal-breakers": a question can be flagged; a big mismatch drops the pair.
- Output includes a short human-readable "why you matched" explanation.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# ---------------------------------------------------------------- questionnaire
@dataclass
class Question:
    id: str
    dimension: str
    text: str
    kind: str                                  # "scale" | "choice"
    options: Optional[List[str]] = None        # for choice
    partial: Optional[Dict[frozenset, float]] = None  # partial credit between choices
    dealbreaker_gap: Optional[int] = None      # scale gap that counts as a deal-breaker


QUESTIONS: List[Question] = [
    # Family
    Question("fam_1", "family", "How important is living near your parents/family?", "scale"),
    Question("fam_2", "family", "Do you want children?", "choice",
             ["yes", "maybe", "no"],
             partial={frozenset(["yes", "maybe"]): 0.5, frozenset(["no", "maybe"]): 0.5}),
    Question("fam_3", "family", "Preferred living setup after marriage", "choice",
             ["joint family", "nuclear", "flexible"],
             partial={frozenset(["joint family", "flexible"]): 0.6,
                      frozenset(["nuclear", "flexible"]): 0.6}),
    # Finances
    Question("fin_1", "finances", "I prefer saving over spending (1 = spender, 5 = saver)", "scale"),
    Question("fin_2", "finances", "Finances should be fully shared in a relationship", "scale"),
    Question("fin_3", "finances", "Comfort with taking financial risks (business, investing)", "scale"),
    # Lifestyle
    Question("life_1", "lifestyle", "Ideal weekend (1 = home & quiet, 5 = out & social)", "scale"),
    Question("life_2", "lifestyle", "How much do you care about fitness/health routines?", "scale"),
    Question("life_3", "lifestyle", "Diet", "choice",
             ["vegetarian", "eggetarian", "non-vegetarian", "vegan"],
             partial={frozenset(["vegetarian", "vegan"]): 0.7,
                      frozenset(["vegetarian", "eggetarian"]): 0.5,
                      frozenset(["eggetarian", "non-vegetarian"]): 0.5}),
    Question("life_4", "lifestyle", "Smoking/drinking is acceptable in a partner", "scale",
             dealbreaker_gap=3),
    # Beliefs
    Question("bel_1", "beliefs", "How important is religion/spirituality in daily life?", "scale",
             dealbreaker_gap=3),
    Question("bel_2", "beliefs", "Open to a partner from a different religion/community?", "scale"),
    # Ambition
    Question("amb_1", "ambition", "Career/business matters more than leisure (1-5)", "scale"),
    Question("amb_2", "ambition", "Willing to relocate for work/opportunity?", "scale"),
    # Communication
    Question("com_1", "communication", "When upset I prefer to talk it out right away (1-5)", "scale"),
    Question("com_2", "communication", "I need a lot of alone time (1-5)", "scale"),
    Question("com_3", "communication", "Expressing affection openly is important (1-5)", "scale"),
]
Q_BY_ID = {q.id: q for q in QUESTIONS}
DIMENSIONS = sorted({q.dimension for q in QUESTIONS})

DIMENSION_LABELS = {
    "family": "family plans", "finances": "attitude to money", "lifestyle": "lifestyle",
    "beliefs": "beliefs & values", "ambition": "ambition & career",
    "communication": "communication style",
}


# ---------------------------------------------------------------- user model
@dataclass
class UserProfile:
    user_id: str
    answers: Dict[str, object]                       # question_id -> int | str
    importance: Dict[str, int] = field(default_factory=dict)  # dimension -> 0..3
    # Optional: self-declared hard filters (age, city, etc.) live elsewhere (DB layer)

    def weight(self, dim: str) -> float:
        # default importance 2 (medium) if user skipped
        return float(self.importance.get(dim, 2))


# ---------------------------------------------------------------- scoring
def question_similarity(q: Question, a, b) -> float:
    if a is None or b is None:
        return 0.5  # unknown -> neutral, don't punish skipped questions
    if q.kind == "scale":
        return 1 - abs(int(a) - int(b)) / 4
    if a == b:
        return 1.0
    if q.partial:
        return q.partial.get(frozenset([a, b]), 0.0)
    return 0.0


@dataclass
class MatchResult:
    score: float                       # 0..100
    dimension_scores: Dict[str, float] # 0..100 each
    reasons: List[str]
    friction: List[str]
    dealbreaker: bool
    resemblance: Optional[str] = None   # "subtle" | "notable" | None (set by the service layer)


def compatibility(u: UserProfile, v: UserProfile) -> MatchResult:
    dim_scores: Dict[str, float] = {}
    dealbreaker = False

    for dim in DIMENSIONS:
        qs = [q for q in QUESTIONS if q.dimension == dim]
        sims = []
        for q in qs:
            a, b = u.answers.get(q.id), v.answers.get(q.id)
            sims.append(question_similarity(q, a, b))
            if (q.kind == "scale" and q.dealbreaker_gap is not None
                    and a is not None and b is not None
                    and abs(int(a) - int(b)) >= q.dealbreaker_gap):
                dealbreaker = True
        dim_scores[dim] = 100 * sum(sims) / len(sims)

    # symmetric weighting: average of both users' importance per dimension
    weights = {d: (u.weight(d) + v.weight(d)) / 2 for d in DIMENSIONS}
    total_w = sum(weights.values()) or 1.0
    score = sum(dim_scores[d] * weights[d] for d in DIMENSIONS) / total_w
    if dealbreaker:
        score *= 0.6  # heavy penalty, but not zero (keeps explainability)

    # explanations: top aligned and weakest dimensions (weighted by importance)
    ranked = sorted(DIMENSIONS, key=lambda d: dim_scores[d], reverse=True)
    reasons = [f"Strong alignment on {DIMENSION_LABELS[d]} ({dim_scores[d]:.0f}%)"
               for d in ranked if dim_scores[d] >= 75 and weights[d] > 0][:3]
    friction = [f"Different views on {DIMENSION_LABELS[d]} ({dim_scores[d]:.0f}%)"
                for d in reversed(ranked) if dim_scores[d] < 50 and weights[d] > 0][:2]
    if dealbreaker:
        friction.append("A potential deal-breaker was detected (see beliefs/lifestyle answers)")

    return MatchResult(round(score, 1),
                       {d: round(s, 1) for d, s in dim_scores.items()},
                       reasons, friction, dealbreaker)


def rank_candidates(me: UserProfile, pool: List[UserProfile], top_n: int = 10):
    results = [(c, compatibility(me, c)) for c in pool if c.user_id != me.user_id]
    results.sort(key=lambda x: x[1].score, reverse=True)
    return results[:top_n]


# ---------------------------------------------------------------- demo
if __name__ == "__main__":
    import random
    random.seed(7)

    def random_user(uid: str) -> UserProfile:
        ans = {}
        for q in QUESTIONS:
            ans[q.id] = random.randint(1, 5) if q.kind == "scale" else random.choice(q.options)
        imp = {d: random.randint(0, 3) for d in DIMENSIONS}
        return UserProfile(uid, ans, imp)

    me = random_user("me")
    pool = [random_user(f"u{i}") for i in range(50)]
    for cand, res in rank_candidates(me, pool, top_n=3):
        print(f"\n{cand.user_id}: {res.score}% {'(deal-breaker)' if res.dealbreaker else ''}")
        for r in res.reasons:
            print("  +", r)
        for f in res.friction:
            print("  -", f)
