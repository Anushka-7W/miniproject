"""Ranking and explanations only. Filtering lives in filtering.py (single source of truth)."""
from typing import List

from app.models import Criterion, Match, Property


def highlights_for(p: Property, criteria: List[Criterion]) -> List[str]:
    """Client-safe reasons a property fits, derived from the client's own selections."""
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
    return reasons


def rank_candidates(candidates: List[Property], criteria: List[Criterion],
                    top_n: int = 3) -> List[Match]:
    """`candidates` have ALREADY passed every filter. Order: most affordable first."""
    ordered = sorted(candidates, key=lambda p: (p.rent, p.number))
    return [Match(property=p, rank=i, highlights=highlights_for(p, criteria))
            for i, p in enumerate(ordered[:top_n], 1)]