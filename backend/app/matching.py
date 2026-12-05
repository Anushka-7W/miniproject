import difflib
from typing import List

from app.models import Property, Requirements, Match


def _loc_similarity(a: str, b: str) -> float:
    a, b = a.lower().strip(), b.lower().strip()
    if a == b or a in b or b in a:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def score_property(p: Property, r: Requirements) -> Match:
    earned = 0.0
    possible = 0.0
    reasons: List[str] = []
    tradeoffs: List[str] = []

    def add(weight: float, fraction: float):
        nonlocal earned, possible
        possible += weight
        earned += weight * fraction

    # Location (30)
    if r.location:
        if _loc_similarity(p.location, r.location) >= 0.8:
            add(30, 1)
            reasons.append(f"Located in {p.location}")
        else:
            add(30, 0)
            tradeoffs.append(f"Located in {p.location}, not {r.location}")

    # Bedrooms (25)
    if r.bedrooms is not None:
        diff = abs(p.bedrooms - r.bedrooms)
        if diff == 0:
            add(25, 1)
            reasons.append(f"Exactly {p.bedrooms} BHK")
        elif diff == 1:
            add(25, 0.4)
            tradeoffs.append(f"{p.bedrooms} BHK instead of requested {r.bedrooms} BHK")
        else:
            add(25, 0)
            tradeoffs.append(f"{p.bedrooms} BHK vs requested {r.bedrooms} BHK")

    # Budget (25)
    if r.budget_max is not None:
        if p.rent <= r.budget_max:
            add(25, 1)
            reasons.append(f"Rent Rs.{p.rent:,} is within budget")
        elif p.rent <= r.budget_max * 1.10:
            over = p.rent - r.budget_max
            if p.negotiable:
                add(25, 0.7)
                tradeoffs.append(f"Rent Rs.{p.rent:,} is Rs.{over:,} above budget but NEGOTIABLE")
            else:
                add(25, 0.4)
                tradeoffs.append(f"Rent Rs.{p.rent:,} is Rs.{over:,} above budget (not negotiable)")
        else:
            add(25, 0)
            tradeoffs.append(f"Rent Rs.{p.rent:,} is Rs.{p.rent - r.budget_max:,} over budget")

    # Deposit (5)
    if r.max_deposit is not None:
        if p.deposit <= r.max_deposit:
            add(5, 1)
            reasons.append(f"Deposit Rs.{p.deposit:,} fits your limit")
        else:
            add(5, 0)
            tradeoffs.append(f"Deposit Rs.{p.deposit:,} exceeds your limit")

    # Pet friendly (8)
    if r.pet_friendly:
        if p.pet_friendly:
            add(8, 1)
            reasons.append("Pet friendly")
        else:
            add(8, 0)
            tradeoffs.append("Not pet friendly")

    # Furnishing (7)
    if r.furnished:
        if p.furnished.lower() == r.furnished.lower():
            add(7, 1)
            reasons.append(f"{p.furnished} as requested")
        elif "semi" in p.furnished.lower() or "semi" in r.furnished.lower():
            add(7, 0.5)
            tradeoffs.append(f"{p.furnished} (you asked for {r.furnished})")
        else:
            add(7, 0)
            tradeoffs.append(f"{p.furnished} (you asked for {r.furnished})")

    # Bathrooms (5)
    if r.bathrooms_min:
        if p.bathrooms >= r.bathrooms_min:
            add(5, 1)
            reasons.append(f"{p.bathrooms} bathrooms")
        else:
            add(5, 0)
            tradeoffs.append(f"Only {p.bathrooms} bathroom(s)")

    score = round(earned / possible * 100, 1) if possible else 0.0
    return Match(property=p, score=score, reasons=reasons, tradeoffs=tradeoffs)


def find_matches(properties: List[Property], r: Requirements,
                 top_n: int = 3, min_score: float = 45.0) -> List[Match]:
    scored = [score_property(p, r) for p in properties]
    scored.sort(key=lambda m: (-m.score, m.property.rent))
    return [m for m in scored if m.score >= min_score][:top_n]