import json
from typing import Optional, Dict, Any

from config import GROQ_API_KEY, GROQ_MODEL

_client = None


def llm_available() -> bool:
    return bool(GROQ_API_KEY)


def _get_client():
    global _client
    if _client is None:
        from groq import Groq
        _client = Groq(api_key=GROQ_API_KEY)
    return _client


def chat_json(system: str, user: str) -> Optional[Dict[str, Any]]:
    """Returns parsed JSON from Groq, or None on any failure (caller falls back)."""
    if not llm_available():
        return None
    try:
        resp = _get_client().chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            temperature=0,
            response_format={"type": "json_object"},
        )
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        print(f"  [LLM warning] Groq JSON call failed ({type(e).__name__}); using fallback.")
        return None


def chat_text(system: str, user: str, temperature: float = 0.3) -> Optional[str]:
    if not llm_available():
        return None
    try:
        resp = _get_client().chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            temperature=temperature,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"  [LLM warning] Groq text call failed ({type(e).__name__}); using fallback.")
        return None