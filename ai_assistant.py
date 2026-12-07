"""
Google Gemini client wrapper for Manam's opt-in AI match coach.

Environment variables (loaded via envfile in main.py):
  - GEMINI_API_KEY       : Google AI Studio API key (required)
  - GEMINI_MODEL         : Model ID (default: gemini-2.5-flash)
  - AI_TIMEOUT_SECONDS   : HTTP timeout in seconds (default: 20)

Privacy contract:
  - Only anonymous values/dimension scores and anonymized answer summaries are sent.
  - Names, emails, cities, ages, photos, and free-text messages are NEVER sent.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT = 20.0


class AIError(Exception):
    """Raised when Gemini is unconfigured, unreachable, rate-limited, or returns bad JSON."""

    def __init__(
        self,
        detail: str,
        user_message: str = "The AI match coach is temporarily unavailable. Please try again shortly.",
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.user_message = user_message


def get_api_key() -> str:
    return (os.environ.get("GEMINI_API_KEY") or "").strip()


def get_model() -> str:
    model = (os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    return model.removeprefix("models/")


def _get_timeout() -> float:
    raw = (os.environ.get("AI_TIMEOUT_SECONDS") or "").strip()
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        return max(1.0, float(raw))
    except ValueError:
        return DEFAULT_TIMEOUT


def is_configured() -> bool:
    """Return True when GEMINI_API_KEY is present in the environment."""
    return bool(get_api_key())


def _request_json(
    path: str,
    payload: Optional[Dict[str, Any]] = None,
    method: str = "POST",
) -> Dict[str, Any]:
    api_key = get_api_key()
    if not api_key:
        raise AIError(
            detail="GEMINI_API_KEY is not set",
            user_message="The AI helper is not set up on this server.",
        )

    url = f"{GEMINI_API_BASE}/{path.lstrip('/')}"
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=_get_timeout()) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:500]
        if exc.code == 429:
            raise AIError(
                detail=f"Gemini quota/rate limit (429): {err_body}",
                user_message="The AI match coach is busy right now. Please try again in a minute.",
            ) from exc
        if exc.code == 404:
            raise AIError(
                detail=f"Gemini model '{get_model()}' not found (404): {err_body}",
                user_message="The configured AI model is unavailable on this server.",
            ) from exc
        raise AIError(
            detail=f"Gemini HTTP {exc.code}: {err_body}",
        ) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AIError(
            detail=f"Network/timeout error calling Gemini: {exc}",
        ) from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AIError(detail=f"Invalid JSON envelope from Gemini: {raw[:500]}") from exc

    if not isinstance(data, dict):
        raise AIError(detail=f"Expected JSON object from Gemini, got {type(data).__name__}")
    return data


def list_models() -> List[str]:
    """List Gemini models supporting generateContent (useful for check_ai.py)."""
    data = _request_json("models", payload=None, method="GET")
    models: List[str] = []
    for item in data.get("models", []):
        methods = item.get("supportedGenerationMethods") or []
        name = item.get("name", "")
        if "generateContent" in methods and name:
            models.append(name.removeprefix("models/"))
    return models


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            cleaned = "\n".join(lines[1:-1]).strip()
    return cleaned


def generate_json(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.6,
    max_tokens: int = 600,
) -> Dict[str, Any]:
    """Call Gemini generateContent and parse a strict JSON object response."""
    model = get_model()
    payload: Dict[str, Any] = {
        "systemInstruction": {
            "parts": [{"text": system_prompt}],
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_prompt}],
            }
        ],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }

    envelope = _request_json(f"models/{model}:generateContent", payload=payload, method="POST")

    candidates = envelope.get("candidates") or []
    if not candidates:
        block_reason = (envelope.get("promptFeedback") or {}).get("blockReason", "unknown")
        raise AIError(detail=f"Gemini returned no candidates (blockReason={block_reason})")

    first = candidates[0]
    parts = ((first.get("content") or {}).get("parts")) or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()

    if not text:
        finish = first.get("finishReason", "unknown")
        raise AIError(detail=f"Gemini returned empty text (finishReason={finish})")

    try:
        parsed = json.loads(_strip_code_fences(text))
    except json.JSONDecodeError as exc:
        raise AIError(detail=f"Gemini returned non-JSON text: {text[:500]}") from exc

    if not isinstance(parsed, dict):
        raise AIError(detail=f"Expected JSON object from Gemini, got {type(parsed).__name__}")

    return parsed


def _clean_str_list(value: Any, limit: int = 4) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        if isinstance(item, str):
            s = item.strip()
            if s:
                out.append(s)
        if len(out) >= limit:
            break
    return out


def coach_match(
    *,
    score: float,
    dimension_scores: Dict[str, float],
    reasons: List[str],
    friction: List[str],
    is_mutual: bool,
    anonymous_traits: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Generate match coaching from strictly anonymous compatibility signals.

    Returns keys expected by streamlit_app.py:
      - summary: str
      - talking_points: List[str]
      - icebreakers: List[str] (populated only when is_mutual is True)
    """
    system_prompt = (
        "You are a warm, grounded compatibility coach for a values-based dating app. "
        "You only receive anonymous values alignment data—never ask for or invent personal details. "
        "Keep advice practical, balanced, and non-judgmental. "
        "Return a JSON object with exact keys:\n"
        '  "summary": string (2-3 sentences on why their values align and any area to navigate thoughtfully),\n'
        '  "talking_points": array of 3-4 short, thoughtful topics to explore together,\n'
        '  "icebreakers": array of 3 warm, natural conversation starters ONLY when is_mutual is true, otherwise [].'
    )

    anonymous_payload = {
        "compatibility_score": round(float(score), 1),
        "dimension_scores": {k: round(float(v), 1) for k, v in dimension_scores.items()},
        "shared_strengths": list(reasons),
        "potential_friction": list(friction),
        "is_mutual": bool(is_mutual),
        "anonymous_value_notes": list(anonymous_traits or []),
    }

    result = generate_json(
        system_prompt=system_prompt,
        user_prompt=f"Generate match coaching JSON from these anonymous values signals:\n{json.dumps(anonymous_payload)}",
        temperature=0.6,
        max_tokens=550,
    )

    summary = result.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise AIError(detail=f"Missing 'summary' in Gemini coach output: {result}")

    talking_points = _clean_str_list(result.get("talking_points"), limit=4)
    if not talking_points:
        raise AIError(detail=f"Missing 'talking_points' in Gemini coach output: {result}")

    # Enforce mutual-match gating in Python regardless of model output.
    icebreakers = _clean_str_list(result.get("icebreakers"), limit=3) if is_mutual else []

    return {
        "summary": summary.strip(),
        "talking_points": talking_points,
        "icebreakers": icebreakers,
    }