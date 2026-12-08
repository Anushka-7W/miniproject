"""Client-facing serialisation. The ONLY code that turns internal property records
into something a client may see.

Safety layers:
  1. ClientProperty is built from an explicit field list - nothing is copied wholesale.
  2. to_dict() is filtered through config.CLIENT_APPROVED_FIELDS.
  3. assert_client_safe() rejects unapproved fields or internal identifiers.
"""
import json
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import config
from app.models import CardRegistry, Match, Property

SORRY = "We're sorry, we don't have what you're looking for right now."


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
    parking: str
    amenities: List[str]
    area_sqft: Optional[int]
    floor: Optional[int]
    nearest_metro: Optional[str]
    metro_distance_km: Optional[float]

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in asdict(self).items()
                if k in config.CLIENT_APPROVED_FIELDS and v is not None and v != "" and v != []}


def sanitize(p: Property) -> ClientProperty:
    # Deliberately NOT included: number, apartment, negotiable, owner_ref, notes, agent, extras.
    return ClientProperty(
        location=p.location, bedrooms=p.bedrooms, bathrooms=p.bathrooms, monthly_rent=p.rent,
        deposit=p.deposit, furnishing=p.furnished, pet_friendly=p.pet_friendly,
        property_type=p.property_type or None, parking=p.parking, amenities=list(p.amenities),
        area_sqft=p.area_sqft or None, floor=p.floor,
        nearest_metro=p.nearest_metro or None, metro_distance_km=p.metro_distance_km,
    )


def _money(v: Any) -> str:
    return f"Rs.{int(v):,}"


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
    rows: List[Dict[str, str]] = []

    def add(label, key, fmt=str):
        if key in f and f[key] not in (None, "", []):
            rows.append({"label": label, "value": fmt(f[key])})

    add("Monthly rent", "monthly_rent", lambda v: f"{_money(v)} / month")
    add("Bedrooms", "bedrooms")
    add("Bathrooms", "bathrooms")
    add("Area", "area_sqft", lambda v: f"{v} sq ft")
    add("Floor", "floor", lambda v: "Ground" if v == 0 else str(v))
    add("Furnishing", "furnishing")
    add("Parking", "parking", lambda v: "No parking" if v == "None" else v)
    add("Pet friendly", "pet_friendly", lambda v: "Yes" if v else "No")
    add("Property type", "property_type")
    add("Amenities", "amenities", lambda v: ", ".join(v))
    if "metro_distance_km" in f:
        where = f"{f['nearest_metro']} metro" if f.get("nearest_metro") else "nearest metro"
        rows.append({"label": "Metro", "value": f"{f['metro_distance_km']:g} km to {where} (approx.)"})
    add("Security deposit", "deposit", _money)
    return rows


def assert_client_safe(payload: Dict[str, Any], internal_properties: List[Property]) -> None:
    for card in payload["cards"]:
        bad = set(card["fields"]) - set(config.CLIENT_APPROVED_FIELDS)
        if bad:
            raise ConfidentialityError(f"Unapproved fields in client payload: {sorted(bad)}")
    blob = json.dumps(payload, ensure_ascii=False).lower()
    for p in internal_properties:
        for secret in (p.number, p.apartment, p.owner_ref):
            if secret and len(secret) >= 3 and secret.lower() in blob:
                raise ConfidentialityError("An internal identifier would reach the client.")


def build_recommendations(matches: List[Match], preferences: List[str], registry: CardRegistry,
                          session_ref: str, total_matching: int, status: str = "ok",
                          notices: Optional[List[str]] = None,
                          comment_notes: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Frontend-ready, consistent schema (also used for the terminal display)."""
    total = len(matches)
    cards = []
    for i, m in enumerate(matches):
        fields = sanitize(m.property).to_dict()
        details = _details(fields) + [{"label": "Note", "value": t} for t in m.tradeoffs]
        if m.in_demand:
            details.append({"label": "Interest", "value": "Other clients are also interested in this home"})
        cards.append({
            "card_id": registry.issue(m.property.number),
            "position": i + 1,
            "total": total,
            "reveal_order": i,
            "is_last": i == total - 1,
            "title": _title(fields),
            "subtitle": fields.get("furnishing", ""),
            "summary": _summary(fields),
            "fields": fields,
            "details": details,
            "highlights": list(m.highlights),
            "tradeoffs": list(m.tradeoffs),
            "in_demand": m.in_demand,
        })

    if cards and status == "ok":
        final_status = "ok"
        message = (f"Here {'is' if total == 1 else 'are'} {total} home{'' if total == 1 else 's'} "
                   f"that match your choices:")
    elif cards:
        final_status = status if status in ("partial_matches", "no_matches") else "partial_matches"
        message = f"{SORRY} Here are some other homes you might like:"
    else:
        final_status = "no_matches"
        message = f"{SORRY} Our team has saved your requirements."

    payload = {
        "schema_version": config.SCHEMA_VERSION,
        "session_ref": session_ref,
        "status": final_status,
        "message": message,
        "notices": list(notices or []),
        "preferences": preferences,
        "comment_notes": comment_notes or {"applied": [], "to_confirm": [], "other_notes_shared": 0},
        "total_matching": total_matching,
        "total": total,
        "display_hints": {"layout": "sequential_cards", "reveal_delay_ms": config.CARD_REVEAL_DELAY_MS},
        "cards": cards,
    }
    assert_client_safe(payload, [m.property for m in matches])
    return payload