"""Client-facing serialisation. The ONLY code that turns internal property records
into something a client may see.

Safety layers:
  1. ClientProperty is built from an explicit field list - nothing is copied wholesale.
  2. to_dict() is filtered through config.CLIENT_APPROVED_FIELDS.
  3. assert_client_safe() rejects any payload containing unapproved fields or internal ids.
"""
import json
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import config
from app.models import CardRegistry, Match, Property


class ConfidentialityError(Exception):
    pass


@dataclass(frozen=True)
class ClientProperty:
    location: str
    bedrooms: int
    bathrooms: int
    monthly_rent: int
    deposit: int
    furnishing: str
    pet_friendly: bool
    property_type: Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in asdict(self).items()
                if k in config.CLIENT_APPROVED_FIELDS and v is not None and v != ""}


def sanitize(p: Property) -> ClientProperty:
    # Deliberately NOT included: number, apartment, negotiable, extras.
    return ClientProperty(
        location=p.location,
        bedrooms=p.bedrooms,
        bathrooms=p.bathrooms,
        monthly_rent=p.rent,
        deposit=p.deposit,
        furnishing=p.furnished,
        pet_friendly=p.pet_friendly,
        property_type=p.property_type or None,
    )


# ---------------------------------------------------------------------------
def _money(v: Any) -> str:
    return f"Rs.{int(v):,}"


_DETAIL_ROWS = [
    ("monthly_rent", "Monthly rent", lambda v: f"{_money(v)} / month"),
    ("bedrooms", "Bedrooms", str),
    ("bathrooms", "Bathrooms", str),
    ("furnishing", "Furnishing", str),
    ("pet_friendly", "Pet friendly", lambda v: "Yes" if v else "No"),
    ("property_type", "Property type", str),
    ("deposit", "Security deposit", _money),
]


def _title(f: Dict[str, Any]) -> str:
    head = " ".join(x for x in (f"{f['bedrooms']} BHK" if "bedrooms" in f else "",
                                f.get("property_type", "")) if x) or "Home"
    return f"{head} in {f['location']}" if "location" in f else head


def _summary(f: Dict[str, Any]) -> str:
    parts = [_title(f)]
    if "monthly_rent" in f:
        parts.append(f"{_money(f['monthly_rent'])}/month")
    if f.get("furnishing"):
        parts.append(f["furnishing"])
    return " | ".join(parts)


def _details(f: Dict[str, Any]) -> List[Dict[str, str]]:
    return [{"label": label, "value": fmt(f[key])} for key, label, fmt in _DETAIL_ROWS if key in f]


def assert_client_safe(payload: Dict[str, Any], internal_properties: List[Property]) -> None:
    for card in payload["cards"]:
        bad = set(card["fields"]) - set(config.CLIENT_APPROVED_FIELDS)
        if bad:
            raise ConfidentialityError(f"Unapproved fields in client payload: {sorted(bad)}")
    blob = json.dumps(payload, ensure_ascii=False).lower()
    for p in internal_properties:
        for secret in (p.number, p.apartment):
            if secret and len(secret) >= 3 and secret.lower() in blob:
                raise ConfidentialityError("An internal identifier would reach the client.")


def build_recommendations(matches: List[Match], preferences: List[str], registry: CardRegistry,
                          session_ref: str, total_matching: int) -> Dict[str, Any]:
    """Frontend-ready, consistent schema (also used for the terminal display)."""
    total = len(matches)
    cards = []
    for i, m in enumerate(matches):
        fields = sanitize(m.property).to_dict()
        cards.append({
            "card_id": registry.issue(m.property.number),   # opaque, per-session
            "position": i + 1,
            "total": total,
            "reveal_order": i,                               # 0-based order for slide-in sequencing
            "is_last": i == total - 1,
            "title": _title(fields),
            "subtitle": fields.get("furnishing", ""),
            "summary": _summary(fields),
            "fields": fields,                                # typed values (approved fields only)
            "details": _details(fields),                     # ready-to-render label/value rows
            "highlights": list(m.highlights),
        })

    if cards:
        message = (f"Here {'is' if total == 1 else 'are'} {total} home{'' if total == 1 else 's'} "
                   f"that match your choices:")
    else:
        message = ("We couldn't find a home that fits all of your choices. "
                   "One of our agents will contact you to discuss alternatives.")

    payload = {
        "schema_version": config.SCHEMA_VERSION,
        "session_ref": session_ref,
        "status": "ok" if cards else "no_matches",
        "message": message,
        "preferences": preferences,
        "total_matching": total_matching,
        "total": total,
        "display_hints": {"layout": "sequential_cards",
                          "reveal_delay_ms": config.CARD_REVEAL_DELAY_MS},
        "cards": cards,
    }
    assert_client_safe(payload, [m.property for m in matches])
    return payload