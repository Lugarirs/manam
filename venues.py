"""
Date-idea engine: a curated, deterministic guide (no AI guessing, so no invented venues).

- `suggest()` ranks places for ONE profile or a PAIR (mutual match) from their lifestyle answers
  (weekend style, fitness, spirituality, money habits, alone-time, diet).
- The catalog is hand-curated and dated. Always tell users to check timings/prices.
- Unknown cities get generic ideas only. Add a city by adding a list to CATALOG (or later, a Places API).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import quote_plus


@dataclass(frozen=True)
class Place:
    name: str
    area: str
    kind: str            # outdoor | spiritual | culture | nature | mall | food | walk | idea
    emoji: str
    tags: frozenset
    price: int           # 0 free, 1 low, 2 medium, 3 high
    blurb: str
    best_time: str = "Anytime in opening hours"
    veg_friendly: bool = True
    far: bool = False    # far from the city centre: better for a later date than a first meet


@dataclass(frozen=True)
class Event:
    name: str
    months: tuple
    when: str
    blurb: str
    tags: frozenset = field(default_factory=frozenset)


def P(name, area, kind, emoji, tags, price, blurb, best="Anytime in opening hours", veg=True, far=False):
    return Place(name, area, kind, emoji, frozenset(tags.split()), price, blurb, best, veg, far)


CATALOG: Dict[str, List[Place]] = {
    "chennai": [
        P("Marina Beach", "Marina", "outdoor", "🌊", "social scenic outdoors", 0,
          "A long city beach for a sunset walk, with sundal and bajji from the carts.", "Early morning or sunset"),
        P("Elliot's Beach", "Besant Nagar", "outdoor", "🏖️", "social scenic outdoors foodie", 0,
          "A calmer beach than Marina with snack stalls and cafés close by.", "Evening"),
        P("Ashtalakshmi Temple", "Besant Nagar", "spiritual", "🛕", "spiritual quiet scenic", 0,
          "A peaceful temple near the sea, good for a quiet, reflective meeting.", "Morning or evening"),
        P("Kapaleeshwarar Temple", "Mylapore", "spiritual", "🛕", "spiritual cultural", 0,
          "A historic temple with a tank and tall gopuram, with filter coffee nearby.", "Morning or evening"),
        P("Mylapore heritage walk", "Mylapore", "walk", "🚶", "cultural outdoors active", 0,
          "Wander the streets around the temple: flower sellers, old houses and coffee stops.", "Early morning"),
        P("Government Museum", "Egmore", "culture", "🏛️", "cultural quiet indoor", 1,
          "A big museum complex with art and a bronze gallery, an easy conversation starter.", "Daytime"),
        P("DakshinaChitra", "ECR", "culture", "🏺", "cultural outdoors", 1,
          "A heritage village museum on South Indian arts and architecture. Allow half a day.", "Daytime", far=True),
        P("Semmozhi Poonga", "Cathedral Road", "nature", "🌳", "nature quiet scenic outdoors", 1,
          "A botanical garden in the middle of the city for a calm walk and chat.", "Morning or late afternoon"),
        P("Adyar Poonga", "Adyar", "nature", "🦢", "nature quiet scenic outdoors", 0,
          "A restored creek-side park with walking paths and birdlife.", "Morning or late afternoon"),
        P("Theosophical Society Gardens", "Adyar", "nature", "🌿", "nature quiet spiritual outdoors", 1,
          "A large, shaded campus with a famous banyan tree. Check visiting hours first.", "Morning"),
        P("Guindy National Park", "Guindy", "nature", "🦌", "nature active outdoors", 1,
          "A small national park inside the city with walking paths. Check timings.", "Morning"),
        P("Madras Crocodile Bank Trust", "ECR", "nature", "🐊", "nature outdoors quirky", 1,
          "A reptile park for a fun, easy day out. Far from the centre, so better for a later date.",
          "Daytime", far=True),
        P("Phoenix Marketcity", "Velachery", "mall", "🛍️", "social indoor foodie", 2,
          "A big mall with cafés and food courts, easy on a hot or rainy day.", "Afternoon or evening"),
        P("Express Avenue", "Royapettah", "mall", "🛍️", "social indoor foodie", 2,
          "Central mall with cafés and a cinema, an easy public first meet.", "Afternoon or evening"),
        P("Murugan Idli Shop", "Several branches", "food", "🍽️", "foodie casual", 0,
          "Classic South Indian tiffin: soft idlis, chutneys and filter coffee. Low pressure.", "Breakfast or dinner"),
        P("Saravana Bhavan", "Several branches", "food", "🍛", "foodie casual", 1,
          "A Chennai institution for vegetarian meals, easy for every diet.", "Lunch or dinner"),
    ],
}

GENERIC_IDEAS: List[Place] = [
    P("Coffee and a walk", "", "idea", "☕", "quiet casual", 1, "Meet at a busy café, then stroll somewhere nearby.", "Afternoon"),
    P("Sunset by the water", "", "idea", "🌅", "scenic outdoors social", 0, "A beach, lake or riverfront at golden hour.", "Sunset"),
    P("Heritage or temple walk", "", "idea", "🚶", "cultural outdoors spiritual", 0, "Explore an old part of town on foot.", "Early morning"),
    P("Bookstore browse", "", "idea", "📚", "quiet cultural indoor", 0, "Pick a book for each other and talk about why.", "Afternoon"),
    P("Board-game café", "", "idea", "🎲", "social indoor casual", 2, "Playful and easy to talk over.", "Evening"),
    P("Cook or taste together", "", "idea", "🍲", "foodie casual", 2, "A cooking class or a street-food crawl.", "Evening"),
    P("Pottery or art workshop", "", "idea", "🎨", "cultural quiet indoor", 2, "Make something together, no pressure to talk.", "Weekend"),
    P("Sunrise hike", "", "idea", "⛰️", "active nature outdoors", 0, "A short, easy trail with a view.", "Sunrise"),
]

EVENTS: Dict[str, List[Event]] = {
    "chennai": [
        Event("Chennai Music & Dance Season (Margazhi)", (12, 1), "Mid-December to January",
              "Carnatic music and dance concerts at sabhas across the city.", frozenset("cultural quiet".split())),
        Event("Mylapore Festival", (1,), "Usually January",
              "Heritage walks, music and kolam around Mylapore.", frozenset("cultural spiritual".split())),
        Event("Pongal celebrations", (1,), "Mid-January",
              "Harvest festival with kolams, food and cultural programmes.", frozenset("cultural social".split())),
        Event("Chennai Book Fair", (1,), "Usually January",
              "Large annual book fair, great for browsing together.", frozenset("cultural quiet".split())),
        Event("Madras Day", (8,), "Around 22 August",
              "Talks and heritage walks celebrating the city's anniversary.", frozenset("cultural active".split())),
        Event("Navaratri golu displays", (9, 10), "September or October",
              "Festive doll displays in homes and temples, plus sundal and music.", frozenset("spiritual cultural".split())),
    ],
}


def maps_url(place: Place, city: str) -> str:
    q = " ".join(x for x in (place.name, place.area if place.area != "Several branches" else "", city.title()) if x)
    return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(q)


def _avg(answers_list: List[dict], qid: str) -> Optional[float]:
    vals = [a[qid] for a in answers_list if isinstance(a.get(qid), int)]
    return sum(vals) / len(vals) if vals else None


def _who(flags: List[bool]) -> Optional[str]:
    if all(flags):
        return "you both" if len(flags) > 1 else "you"
    return "one of you" if any(flags) else None


def score_place(p: Place, answers_list: List[dict]):
    """Returns (score, reasons) or None if the place should be excluded."""
    pair = len(answers_list) > 1
    score, reasons = 0.0, []

    def per(qid, cond):
        return [cond(a[qid]) for a in answers_list if isinstance(a.get(qid), int)]

    # diet: exclude non-veg-friendly food places if anyone is vegetarian/vegan
    if p.kind == "food" and not p.veg_friendly and any(a.get("life_3") in ("vegetarian", "vegan") for a in answers_list):
        return None

    social = _avg(answers_list, "life_1")
    if social is not None:
        if social <= 2.5:
            if "quiet" in p.tags:
                score += 2; w = _who(per("life_1", lambda v: v <= 2.5))
                reasons.append(f"A calm setting, which suits {w} (quiet weekends)")
            if "social" in p.tags:
                score -= 1
        elif social >= 3.5:
            if "social" in p.tags:
                score += 2; w = _who(per("life_1", lambda v: v >= 3.5))
                reasons.append(f"A lively spot, which suits {w} (out-and-about weekends)")
        else:
            if "scenic" in p.tags:
                score += 1; reasons.append("Scenic and easy, a balanced pick for different weekend styles")

    active = _avg(answers_list, "life_2")
    if active is not None and active >= 3.5 and ("active" in p.tags or "nature" in p.tags):
        score += 2 if "active" in p.tags else 1
        reasons.append(f"Gets you moving, which suits {_who(per('life_2', lambda v: v >= 3.5))} (fitness matters)")

    spiritual = _avg(answers_list, "bel_1")
    if spiritual is not None:
        if spiritual >= 3.5 and "spiritual" in p.tags:
            score += 2; reasons.append(f"A spiritual setting, which matters to {_who(per('bel_1', lambda v: v >= 3.5))}")
        elif spiritual <= 2 and "spiritual" in p.tags:
            score -= 0.5

    saver = _avg(answers_list, "fin_1")
    if saver is not None and saver >= 3.5:
        if p.price <= 1:
            score += 1; reasons.append("Easy on the wallet, matching a saver mindset")
        elif p.price >= 3:
            score -= 1

    alone = _avg(answers_list, "com_2")
    if alone is not None and alone >= 3.5 and "quiet" in p.tags:
        score += 1; reasons.append("Quiet enough to actually talk, good if you need space to recharge")

    if "scenic" in p.tags:
        score += 0.5
    if p.far:
        score -= 1
    return score, reasons


def suggest(answers_list: List[dict], city: str, month: int, limit: int = 6) -> dict:
    """answers_list has one dict (just you) or two (you + a mutual match)."""
    key = (city or "").strip().lower()
    pool = CATALOG.get(key, [])
    local = key in CATALOG
    candidates = pool if pool else GENERIC_IDEAS
    scored = []
    for p in candidates:
        r = score_place(p, answers_list)
        if r is not None:
            scored.append((r[0], p, r[1]))
    scored.sort(key=lambda x: (-x[0], x[1].name))

    # variety: at most 2 of the same kind
    picked, per_kind = [], {}
    for sc, p, reasons in scored:
        if per_kind.get(p.kind, 0) >= 2:
            continue
        per_kind[p.kind] = per_kind.get(p.kind, 0) + 1
        picked.append((sc, p, reasons))
        if len(picked) >= limit:
            break

    places = [{
        "name": p.name, "area": p.area, "kind": p.kind, "emoji": p.emoji,
        "price": ["Free", "₹", "₹₹", "₹₹₹"][p.price], "best_time": p.best_time, "blurb": p.blurb,
        "reasons": reasons or ["A safe, public, easy-going choice"],
        "far": p.far, "map_url": maps_url(p, city) if p.kind != "idea" else
        "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{p.name} near {city.title()}"),
    } for _, p, reasons in picked]

    events = [{"name": e.name, "when": e.when, "blurb": e.blurb,
               "happening_now": month in e.months,
               "soon": ((month % 12) + 1) in e.months and month not in e.months}
              for e in EVENTS.get(key, []) if month in e.months or ((month % 12) + 1) in e.months]
    return {"city_guide": local, "places": places, "events": events,
            "note": "Check opening hours, prices and event dates before you go. Meet in public and tell a friend."
                    if local else "We don't have a local guide for this city yet, so these are general ideas."}
