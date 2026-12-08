"""The single place where property filtering is defined (deterministic, no LLM).
Only 'filter' mode answers narrow the list; 'preference' answers rank and 'profile'
answers are information for the agent."""
from typing import Iterable, List

from app.models import Property, Criterion, Answer, Requirements


def _norm(value):
    return value.strip().lower() if isinstance(value, str) else value


def matches(p: Property, c: Criterion) -> bool:
    actual = getattr(p, c.key, None)
    if c.op == "contains":
        return isinstance(actual, (list, tuple, set)) and c.value in actual
    if actual is None or actual == "":
        return False
    if c.op == "eq":
        return _norm(actual) == _norm(c.value)
    if c.op == "in":
        return _norm(actual) in {_norm(v) for v in c.value}
    if c.op == "max":
        return actual <= c.value
    if c.op == "min":
        return actual >= c.value
    if c.op == "is_true":
        return bool(actual) is True
    return False


def apply_criteria(properties: Iterable[Property], criteria: Iterable[Criterion]) -> List[Property]:
    criteria = list(criteria)
    return [p for p in properties if all(matches(p, c) for c in criteria)]


def active_criteria(answers: Iterable[Answer]) -> List[Criterion]:
    return [a.criterion for a in answers
            if a.criterion is not None and getattr(a, "mode", "filter") == "filter"]


def preference_answers(answers: Iterable[Answer]) -> List[Answer]:
    return [a for a in answers if a.criterion is not None and getattr(a, "mode", "filter") == "preference"]


def filter_by_answers(properties: Iterable[Property], answers: Iterable[Answer]) -> List[Property]:
    return apply_criteria(properties, active_criteria(answers))


def requirements_from(criteria: Iterable[Criterion]) -> Requirements:
    r = Requirements()
    for c in criteria:
        if c.key == "location":
            r.location = c.value
        elif c.key == "bedrooms":
            r.bedrooms = c.value
        elif c.key == "rent" and c.op == "max":
            r.budget_max = c.value
        elif c.key == "deposit" and c.op == "max":
            r.max_deposit = c.value
        elif c.key == "bathrooms" and c.op == "min":
            r.bathrooms_min = c.value
        elif c.key == "pet_friendly":
            r.pet_friendly = True
        elif c.key == "furnished":
            r.furnished = c.value
        elif c.key == "property_type":
            r.property_type = c.value
        elif c.key in ("car_parking", "bike_parking"):
            label = "Car parking" if c.key == "car_parking" else "Bike parking"
            r.parking = f"{r.parking} + {label}" if r.parking else label
        elif c.key == "amenities":
            r.amenities = (r.amenities or []) + [c.value]
        elif c.key == "metro_distance_km":
            r.metro_km = c.value
    return r