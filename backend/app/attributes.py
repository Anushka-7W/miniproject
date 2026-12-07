"""Attribute catalog + answer-option generation.

Every option is built from the properties that currently remain, so a client can
never be offered a location, budget, or feature that does not exist in the data.
"""
from dataclasses import dataclass
from typing import Any, Callable, Dict, List

import config
from app.filtering import matches
from app.models import Criterion, Property


@dataclass
class Option:
    label: str
    criterion: Criterion
    count: int


def _money(v: Any) -> str:
    return f"Rs.{int(v):,}"


@dataclass(frozen=True)
class AttributeSpec:
    key: str              # Property attribute name (also the Answer key)
    label: str
    client_field: str     # matching name in config.CLIENT_APPROVED_FIELDS
    question: str
    kind: str             # category | ceiling | minimum | flag | distance | multi
    label_fn: Callable[[Any], str] = str
    step: int = 1
    flag_label: str = ""


ATTRIBUTES: List[AttributeSpec] = [
    AttributeSpec("location", "Location", "location",
                  "Which area would you like to live in?", "category"),
    AttributeSpec("bedrooms", "Bedrooms", "bedrooms",
                  "How many bedrooms do you need?", "category", label_fn=lambda v: f"{v} BHK"),
    AttributeSpec("rent", "Monthly rent", "monthly_rent",
                  "What is your maximum monthly rent?", "ceiling", label_fn=_money, step=1000),
    AttributeSpec("property_type", "Property type", "property_type",
                  "What type of property are you looking for?", "category"),
    AttributeSpec("furnished", "Furnishing", "furnishing",
                  "What kind of furnishing do you prefer?", "category"),
    AttributeSpec("pet_friendly", "Pets", "pet_friendly",
                  "Do you need a pet-friendly home?", "flag", flag_label="Yes, it must be pet friendly"),
    AttributeSpec("car_parking", "Car parking", "parking",
                  "Do you need car parking?", "flag", flag_label="Yes, car parking is needed"),
    AttributeSpec("bike_parking", "Bike parking", "parking",
                  "Do you need bike parking?", "flag", flag_label="Yes, bike parking is needed"),
    AttributeSpec("metro_distance_km", "Metro access", "metro_distance_km",
                  "How close should the nearest metro station be?", "distance",
                  label_fn=lambda v: f"Within {v:g} km of a metro station"),
    AttributeSpec("amenity", "Amenities", "amenities",
                  "Is there an amenity you would like the building to have?", "multi"),
    AttributeSpec("bathrooms", "Bathrooms", "bathrooms",
                  "How many bathrooms do you need at minimum?", "minimum", label_fn=lambda v: f"{v}+ bathrooms"),
    AttributeSpec("deposit", "Security deposit", "deposit",
                  "What is the highest security deposit you are comfortable with?", "ceiling",
                  label_fn=_money, step=5000),
]
ATTRIBUTES_BY_KEY: Dict[str, AttributeSpec] = {a.key: a for a in ATTRIBUTES}


def _count(candidates: List[Property], criterion: Criterion) -> int:
    return sum(1 for p in candidates if matches(p, criterion))


def _distinct_values(candidates: List[Property], key: str) -> List[Any]:
    seen: Dict[Any, Any] = {}
    for p in candidates:
        v = getattr(p, key, None)
        if v is None or v == "":
            continue
        seen.setdefault(v.strip().lower() if isinstance(v, str) else v, v)
    return sorted(seen.values(), key=lambda v: v.lower() if isinstance(v, str) else v)


def _round_up(value: int, step: int) -> int:
    return int(-(-value // step) * step)


def _category_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    values = _distinct_values(candidates, spec.key)
    if len(values) < 2:
        return []
    options = []
    for v in values:
        crit = Criterion(spec.key, "eq", v)
        options.append(Option(spec.label_fn(v), crit, _count(candidates, crit)))
    return options


def _ceiling_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    values = sorted(getattr(p, spec.key) for p in candidates if getattr(p, spec.key, 0) > 0)
    distinct = sorted(set(values))
    if len(distinct) < 2:
        return []
    top, n = distinct[-1], len(values)
    thresholds = {_round_up(values[min(n - 1, int(q * n))], spec.step) for q in (0.25, 0.5, 0.75)}
    thresholds = sorted(t for t in thresholds if t < top)
    if not thresholds:
        thresholds = [distinct[0]]
    options, last_count = [], None
    for t in thresholds:
        crit = Criterion(spec.key, "max", t)
        count = _count(candidates, crit)
        if count == last_count:
            continue
        options.append(Option(f"Up to {spec.label_fn(t)}", crit, count))
        last_count = count
    return options


def _minimum_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    values = sorted({getattr(p, spec.key) for p in candidates if getattr(p, spec.key, 0) > 0})
    if len(values) < 2:
        return []
    options = []
    for v in values[1:]:
        crit = Criterion(spec.key, "min", v)
        options.append(Option(spec.label_fn(v), crit, _count(candidates, crit)))
    return options


def _flag_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    flags = {bool(getattr(p, spec.key)) for p in candidates}
    if flags != {True, False}:
        return []
    crit = Criterion(spec.key, "is_true")
    return [Option(spec.flag_label, crit, _count(candidates, crit))]


def _distance_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    values = sorted(p.metro_distance_km for p in candidates if p.metro_distance_km is not None)
    if len(set(values)) < 2:
        return []
    options, last = [], None
    for t in (0.5, 1.0, 1.5, 2.0, 3.0):
        if t >= values[-1]:           # a limit >= the farthest property would not narrow anything
            break
        crit = Criterion("metro_distance_km", "max", t)
        count = _count(candidates, crit)
        if count == 0 or count == last:
            continue
        options.append(Option(spec.label_fn(t), crit, count))
        last = count
    return options


def _multi_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    n = len(candidates)
    counts: Dict[str, int] = {}
    for p in candidates:
        for a in p.amenities:
            counts[a] = counts.get(a, 0) + 1
    options = [Option(a, Criterion("amenities", "contains", a), c)
               for a, c in sorted(counts.items()) if c < n]      # skip amenities everyone has
    return options if len(options) >= 2 else []


_BUILDERS = {
    "category": _category_options,
    "ceiling": _ceiling_options,
    "minimum": _minimum_options,
    "flag": _flag_options,
    "distance": _distance_options,
    "multi": _multi_options,
}


def build_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    return _BUILDERS[spec.kind](spec, candidates)


def askable_attributes(candidates: List[Property], answered_keys: set) -> Dict[str, List[Option]]:
    """Attributes that are (a) not answered yet, (b) allowed to be shown to clients and
    (c) still informative for the remaining properties. Maps key -> options."""
    out: Dict[str, List[Option]] = {}
    for spec in ATTRIBUTES:
        if spec.key in answered_keys:
            continue
        if spec.client_field not in config.CLIENT_APPROVED_FIELDS:
            continue
        options = build_options(spec, candidates)
        if options:
            out[spec.key] = options
    return out