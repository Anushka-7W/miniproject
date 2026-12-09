"""Ranking and explanations only. Filtering lives in filtering.py."""
from typing import Any, Dict, List, Optional, Set

import config
from app.filtering import matches
from app.models import Criterion, Match, Property


def highlights_for(p: Property, criteria: List[Criterion]) -> List[str]:
    """Client-safe reasons a property fits, derived from the client's own menu selections."""
    reasons: List[str] = []
    for c in criteria:
        if c.key == "location":
            reasons.append(f"Located in {p.location}")
        elif c.key == "bedrooms":
            reasons.append(f"{p.bedrooms} BHK")
        elif c.key == "rent" and c.op == "max":
            reasons.append(f"Rs.{p.rent:,}/month, within your budget")
        elif c.key == "deposit" and c.op == "max":
            reasons.append(f"Security deposit Rs.{p.deposit:,}, within your limit")
        elif c.key == "pet_friendly":
            reasons.append("Pet friendly")
        elif c.key == "furnished":
            reasons.append(f"{p.furnished} as requested")
        elif c.key == "bathrooms" and c.op == "min":
            reasons.append(f"{p.bathrooms} bathrooms")
        elif c.key == "property_type":
            reasons.append(f"{p.property_type}")
        elif c.key == "car_parking":
            reasons.append("Car parking available")
        elif c.key == "bike_parking":
            reasons.append("Bike parking available")
        elif c.key == "metro_distance_km":
            reasons.append(f"About {p.metro_distance_km:g} km from {p.nearest_metro} metro")
        elif c.key == "amenities":
            reasons.append(f"Has {c.value}")
    return reasons


def _meets(p: Property, req: Dict[str, Any]) -> bool:
    return all(matches(p, c) for c in req["criteria"])


def negotiation_note(req: Dict[str, Any], p: Property) -> str:
    """Client-safe note for a flexible preference the home does not meet."""
    crit = (req.get("criteria") or [None])[0]
    key = getattr(crit, "key", "")
    if key == "pet_friendly":
        return "Not listed as pet friendly - we could negotiate about pets with the owner."
    if key == "furnished":
        if p.furnished:
            return f"This home is {p.furnished.lower()} - furnishing is often flexible and can be discussed with the owner."
        return "Furnishing differs from your preference - it can often be discussed with the owner."
    if key == "property_type":
        if p.property_type:
            return f"This is a {p.property_type}, not your preferred type - our team can talk through the options with you."
        return "The property type differs from your preference - our team can talk through the options with you."
    if key in ("car_parking", "bike_parking"):
        return "The parking you asked for isn't listed - we can check with the owner about arrangements."
    if key == "amenities":
        return f"{crit.value} isn't listed - we can check with the owner."
    if key == "metro_distance_km":
        return "The metro is a little further than you preferred."
    return f"Doesn't fully match your preference ({req['label']}) - this may be negotiable."


def _demand_bucket(demand: Dict[str, int], number: str) -> int:
    return min(demand.get(number, 0), config.PROPERTY_MAX_ACTIVE_CLAIMS)


def rank_candidates(candidates: List[Property], criteria: List[Criterion],
                    hard: List[Dict[str, Any]], soft: List[Dict[str, Any]],
                    stretch: Set[str], ceiling: Optional[int], top_n: int = 3,
                    demand: Optional[Dict[str, int]] = None) -> List[Match]:
    """Order: fewest unmet hard requirements, most soft preferences met, in-budget before
    stretch-budget, fewer other active enquiries, then most affordable."""
    demand = demand or {}
    rows = []
    for p in candidates:
        unmet = [r["label"] for r in hard if not _meets(p, r)]
        hits = [r["label"] for r in soft if _meets(p, r)]
        missed = [r for r in soft if not _meets(p, r)]
        key = (len(unmet), -len(hits), p.number in stretch, _demand_bucket(demand, p.number), p.rent, p.number)
        rows.append((key, p, unmet, hits, missed))
    rows.sort(key=lambda t: t[0])

    out: List[Match] = []
    for i, (_, p, unmet, hits, missed) in enumerate(rows[:top_n], 1):
        is_stretch = p.number in stretch
        highlights = highlights_for(p, criteria)
        highlights += [f"Meets your requirement: {r['label']}" for r in hard if r["label"] not in unmet]
        highlights += [f"Matches your preference: {h}" for h in hits]
        tradeoffs = [f"Does not include: {u}" for u in unmet]
        tradeoffs += [negotiation_note(r, p) for r in missed]
        if is_stretch and ceiling:
            tradeoffs.append(f"Rent is Rs.{p.rent - ceiling:,} above the budget you selected")
        why = (f"rank {i}: unmet hard={len(unmet)}, soft preferences met={len(hits)}/{len(hits) + len(missed)}, "
               f"stretch budget={'yes' if is_stretch else 'no'}, "
               f"other active enquiries={demand.get(p.number, 0)}, rent Rs.{p.rent:,}")
        out.append(Match(property=p, rank=i, highlights=highlights, tradeoffs=tradeoffs,
                         soft_hits=hits, unmet=unmet, stretch=is_stretch, why=why,
                         in_demand=demand.get(p.number, 0) > 0))
    return out


def closest_alternatives(pool: List[Property], reqs: List[Dict[str, Any]], top_n: int = 3,
                         demand: Optional[Dict[str, int]] = None) -> List[Match]:
    """When nothing matches: homes meeting the most of the client's requirements."""
    demand = demand or {}
    rows = []
    for p in pool:
        unmet = [r["label"] for r in reqs if not _meets(p, r)]
        rows.append(((len(unmet), _demand_bucket(demand, p.number), p.rent, p.number), p, unmet))
    rows.sort(key=lambda t: t[0])
    out: List[Match] = []
    for i, (_, p, unmet) in enumerate(rows[:top_n], 1):
        met = [r["label"] for r in reqs if r["label"] not in unmet]
        out.append(Match(property=p, rank=i,
                         highlights=[f"Matches your choice: {m}" for m in met],
                         tradeoffs=[f"Differs from your choice: {u}" for u in unmet],
                         unmet=unmet,
                         why=f"alternative {i}: meets {len(met)} of {len(reqs)} requirements, rent Rs.{p.rent:,}",
                         in_demand=demand.get(p.number, 0) > 0))
    return out