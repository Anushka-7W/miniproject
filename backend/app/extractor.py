import re
import difflib
from typing import Dict, Any, List, Optional

from app import llm

FURNISHED_VALUES = ["Furnished", "Semi-Furnished", "Unfurnished"]

FOLLOWUP_FALLBACK = {
    "location": "Which area or locality are you looking for?",
    "bedrooms": "How many bedrooms (BHK) do you need?",
    "budget_max": "What is your maximum monthly rent budget (in Rs.)?",
}


# ---------- LLM-based extraction ----------
def _llm_extract(message: str, locations: List[str]) -> Optional[Dict[str, Any]]:
    system = (
        "You extract rental requirements from a customer's message for a real estate agency in Bengaluru. "
        "Return ONLY a JSON object with these keys (use null if not explicitly stated): "
        "location (string; pick the closest from KNOWN_LOCATIONS if possible), "
        "bedrooms (int), budget_min (int, INR per month), budget_max (int, INR per month), "
        "bathrooms_min (int), pet_friendly (true/null), "
        "furnished (one of 'Furnished','Semi-Furnished','Unfurnished', or null), max_deposit (int, INR). "
        "Convert '25k' to 25000 and '1 lakh' to 100000. Never guess values the customer did not state. "
        f"KNOWN_LOCATIONS: {locations}"
    )
    return llm.chat_json(system, message)


# ---------- Rule-based fallback ----------
def _rule_based(message: str, locations: List[str]) -> Dict[str, Any]:
    t = message.lower()
    out: Dict[str, Any] = {}

    m = re.search(r"(\d+)\s*bhk", t) or re.search(r"(\d+)\s*-?\s*bed", t)
    if m:
        out["bedrooms"] = int(m.group(1))

    m = re.search(r"(\d+)\s*\+?\s*bath", t)
    if m:
        out["bathrooms_min"] = int(m.group(1))

    # remove bhk/bed/bath phrases so they aren't read as money
    t_money = re.sub(r"\d+\s*\+?\s*-?\s*(bhk|bed\w*|bath\w*)", " ", t)
    amounts = []
    for num, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lac)?", t_money):
        value = float(num.replace(",", ""))
        if unit in ("k", "thousand"):
            value *= 1000
        elif unit in ("lakh", "lac"):
            value *= 100000
        if value >= 3000:
            amounts.append(int(value))
    if len(amounts) == 1:
        out["budget_max"] = amounts[0]
    elif len(amounts) >= 2:
        out["budget_min"], out["budget_max"] = min(amounts[:2]), max(amounts[:2])

    for loc in locations:
        if loc.lower() in t:
            out["location"] = loc
            break

    if any(w in t for w in ["pet", "dog", "cat"]) and "no pet" not in t:
        out["pet_friendly"] = True

    if "semi" in t:
        out["furnished"] = "Semi-Furnished"
    elif "unfurnished" in t:
        out["furnished"] = "Unfurnished"
    elif "furnished" in t:
        out["furnished"] = "Furnished"

    return out


# ---------- Sanitising ----------
def _clean(data: Dict[str, Any], locations: List[str]) -> Dict[str, Any]:
    clean: Dict[str, Any] = {}
    for key in ["bedrooms", "bathrooms_min", "budget_min", "budget_max", "max_deposit"]:
        v = data.get(key)
        try:
            if v is not None:
                clean[key] = int(v)
        except (TypeError, ValueError):
            pass
    if data.get("pet_friendly") is True:
        clean["pet_friendly"] = True
    f = data.get("furnished")
    if f:
        for opt in FURNISHED_VALUES:
            if str(f).strip().lower() == opt.lower():
                clean["furnished"] = opt
    loc = data.get("location")
    if loc:
        match = difflib.get_close_matches(str(loc), locations, n=1, cutoff=0.6)
        clean["location"] = match[0] if match else str(loc)
    return clean


def extract_requirements(message: str, locations: List[str]) -> Dict[str, Any]:
    data = _llm_extract(message, locations)
    source = "Groq LLM"
    if data is None:
        data = _rule_based(message, locations)
        source = "rule-based fallback"
    cleaned = _clean(data, locations)
    print(f"  [TOOL extract_requirements via {source}] -> {cleaned}")
    return cleaned


def next_question(missing: List[str], known_summary: str) -> str:
    system = (
        "You are a friendly assistant for a small real estate agency. Ask the customer ONE short, natural "
        "follow-up question to get the missing detail(s). Return JSON: {\"question\": \"...\"}."
    )
    user = f"Already known: {known_summary}. Still missing: {missing}. Ask for the first missing one only."
    data = llm.chat_json(system, user)
    if data and isinstance(data.get("question"), str) and data["question"].strip():
        return data["question"].strip()
    return FOLLOWUP_FALLBACK[missing[0]]