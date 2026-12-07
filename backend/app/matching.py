"""Ranking and explanations only. Filtering lives in filtering.py."""
from typing import Any, Dict, List, Optional, Set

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


def rank_candidates(candidates: List[Property], criteria: List[Criterion],
                    hard: List[Dict[str, Any]], soft: List[Dict[str, Any]],
                    stretch: Set[str], ceiling: Optional[int], top_n: int = 3) -> List[Match]:
    """Order: fewest unmet hard requirements, most soft preferences met, in-budget before
    stretch-budget, then most affordable."""
    rows = []
    for p in candidates:
        unmet = [r["label"] for r in hard if not _meets(p, r)]
        hits = [r["label"] for r in soft if _meets(p, r)]
        rows.append(((len(unmet), -len(hits), p.number in stretch, p.rent, p.number), p, unmet, hits))
    rows.sort(key=lambda t: t[0])

    out: List[Match] = []
    for i, (_, p, unmet, hits) in enumerate(rows[:top_n], 1):
        is_stretch = p.number in stretch
        highlights = highlights_for(p, criteria)
        highlights += [f"Meets your requirement: {r['label']}" for r in hard if r["label"] not in unmet]
        highlights += [f"Matches your preference: {h}" for h in hits]
        tradeoffs = [f"Does not include: {u}" for u in unmet]
        if is_stretch and ceiling:
            tradeoffs.append(f"Rent is Rs.{p.rent - ceiling:,} above the budget you selected")
        why = (f"rank {i}: unmet hard={len(unmet)}, soft preferences met={len(hits)}, "
               f"stretch budget={'yes' if is_stretch else 'no'}, rent Rs.{p.rent:,}")
        out.append(Match(property=p, rank=i, highlights=highlights, tradeoffs=tradeoffs,
                         soft_hits=hits, unmet=unmet, stretch=is_stretch, why=why))
    return out