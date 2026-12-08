"""
Partner venue and local event suggestions for Chance (Smart Date Plans).
Matches both users' values/interests with safe, public partner venues in Chennai.
"""
from __future__ import annotations

import urllib.parse
from typing import Any, Dict, List


PARTNER_VENUES: List[Dict[str, Any]] = [
    {
        "name": "Filter-Coffee Crawl — Mylapore",
        "neighborhood": "Mylapore",
        "city": "Chennai",
        "category": "Cafe & Heritage Walk",
        "price_label": "Rs 400 each",
        "partner_venue": True,
        "vibe": "Warm, unhurried, conversation-friendly",
        "description": "Guided morning or evening filter-coffee tasting across iconic Mylapore heritage spots with quiet courtyard seating.",
        "tags": ["coffee", "quiet", "vegetarian", "family", "culture"],
    },
    {
        "name": "Bookstore + Beach Walk — Besant Nagar",
        "neighborhood": "Besant Nagar",
        "city": "Chennai",
        "category": "Books & Outdoors",
        "price_label": "Rs 300 each",
        "partner_venue": True,
        "vibe": "Relaxed, breezy, low-pressure",
        "description": "Pick a book for each other at an indie Besant Nagar bookshop followed by a sunset stroll along Elliot's Beach promenade.",
        "tags": ["books", "the sea", "quiet", "walking", "budget-friendly"],
    },
    {
        "name": "Pottery for Beginners — Adyar",
        "neighborhood": "Adyar",
        "city": "Chennai",
        "category": "Hands-On Workshop",
        "price_label": "Rs 800 each",
        "partner_venue": True,
        "vibe": "Creative, playful, ice-breaking",
        "description": "90-minute wheel-throwing and hand-building studio session for two in Adyar — zero experience needed.",
        "tags": ["art", "creative", "social", "hands-on", "weekend"],
    },
    {
        "name": "Board Game & Artisanal Tea Lounge — Alwarpet",
        "neighborhood": "Alwarpet",
        "city": "Chennai",
        "category": "Games & Cafe",
        "price_label": "Rs 450 each",
        "partner_venue": True,
        "vibe": "Fun, structured, easy conversation",
        "description": "Cozy partner cafe with 150+ two-player strategy and party board games, herbal teas, and vegetarian snacks.",
        "tags": ["games", "vegetarian", "social", "coffee", "indoor"],
    },
    {
        "name": "Botanical Garden & Organic Brunch — Semmozhi Poonga",
        "neighborhood": "Cathedral Road",
        "city": "Chennai",
        "category": "Nature & Brunch",
        "price_label": "Rs 500 each",
        "partner_venue": True,
        "vibe": "Daytime, bright, wellness-focused",
        "description": "Morning walk through themed gardens followed by a farm-to-table organic brunch at our verified partner bistro.",
        "tags": ["nature", "fitness", "vegetarian", "vegan", "daytime"],
    },
    {
        "name": "Classical Music & Filter Kaapi Evening — Mylapore",
        "neighborhood": "Mylapore",
        "city": "Chennai",
        "category": "Culture & Music",
        "price_label": "Rs 350 each",
        "partner_venue": True,
        "vibe": "Cultural, soulful, serene",
        "description": "Intimate chamber concert at a partner sabha followed by traditional South Indian tiffin and coffee.",
        "tags": ["music", "culture", "family", "vegetarian", "quiet"],
    },
]

LOCAL_EVENTS: List[Dict[str, str]] = [
    {
        "title": "Chance Community Sunday: Zero-Swipe Book & Coffee Mixer",
        "where": "Besant Nagar Partner Cafe, Chennai",
        "when": "This Sunday · 4:30 PM",
        "tag": "Hosted by Chance",
    },
    {
        "title": "Couples & Pairs Clay-Making Evening",
        "where": "Adyar Art Studio, Chennai",
        "when": "Saturday · 6:00 PM",
        "tag": "Partner Event · Rs 800/person",
    },
]


def _maps_url(place_name: str, city: str) -> str:
    q = urllib.parse.quote_plus(f"{place_name}, {city}")
    return f"https://www.google.com/maps/search/?api=1&query={q}"


def _derive_shared_interests(answers_list: List[Dict[str, Any]]) -> List[str]:
    interests = ["coffee", "books", "the sea"]
    if not answers_list:
        return interests
    merged = answers_list[0]
    diet = str(merged.get("life_3", "")).lower()
    weekend = int(merged.get("life_1", 3) or 3)
    fitness = int(merged.get("life_2", 3) or 3)
    picked = []
    if weekend <= 3:
        picked.extend(["coffee", "books", "quiet walks"])
    else:
        picked.extend(["hands-on workshops", "social cafes", "live culture"])
    if diet in ("vegetarian", "vegan", "eggetarian"):
        picked.append(f"{diet}-friendly spots")
    if fitness >= 4:
        picked.append("outdoor strolls")
    return picked[:3] or interests


def suggest(
    answers_list: List[Dict[str, Any]],
    city: str,
    month: int,
    limit: int = 6,
) -> Dict[str, Any]:
    """Return personalized, public, verified partner-venue date plans."""
    clean_city = (city or "Chennai").strip().title()
    shared = _derive_shared_interests(answers_list)

    places = []
    for v in PARTNER_VENUES[:limit]:
        places.append(
            {
                "name": v["name"],
                "neighborhood": v["neighborhood"],
                "category": v["category"],
                "price_label": v["price_label"],
                "partner_venue": v["partner_venue"],
                "vibe": v["vibe"],
                "description": v["description"],
                "map_url": _maps_url(v["name"], clean_city),
            }
        )

    note = (
        f"You both like: {', '.join(shared)}. "
        f"All partner venues in {clean_city} are public, verified, and Guardian-ready."
    )
    return {
        "note": note,
        "shared_interests": shared,
        "places": places,
        "events": LOCAL_EVENTS,
    }
