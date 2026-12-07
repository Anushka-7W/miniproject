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
    label: str            # text shown to the client
    criterion: Criterion  # deterministic filter applied if chosen
    count: int            # remaining properties that satisfy it


def _money(v: Any) -> str:
    return f"Rs.{int(v):,}"


@dataclass(frozen=True)
class AttributeSpec:
    key: str              # Property attribute name (also the Criterion key)
    label: str            # topic name
    client_field: str     # matching name in config.CLIENT_APPROVED_FIELDS
    question: str         # default question text
    kind: str             # "category" | "ceiling" | "minimum" | "flag"
    label_fn: Callable[[Any], str] = str
    step: int = 1         # rounding step for "ceiling" thresholds
    flag_label: str = ""  # option text for "flag" attributes


ATTRIBUTES: List[AttributeSpec] = [
    AttributeSpec("location", "Location", "location",
                  "Which area would you like to live in?", "category"),
    AttributeSpec("bedrooms", "Bedrooms", "bedrooms",
                  "How many bedrooms do you need?", "category",
                  label_fn=lambda v: f"{v} BHK"),
    AttributeSpec("rent", "Monthly rent", "monthly_rent",
                  "What is your maximum monthly rent?", "ceiling",
                  label_fn=_money, step=1000),
    AttributeSpec("furnished", "Furnishing", "furnishing",
                  "What kind of furnishing do you prefer?", "category"),
    AttributeSpec("property_type", "Property type", "property_type",
                  "What type of property are you looking for?", "category"),
    AttributeSpec("pet_friendly", "Pets", "pet_friendly",
                  "Do you need a pet-friendly home?", "flag",
                  flag_label="Yes, it must be pet friendly"),
    AttributeSpec("bathrooms", "Bathrooms", "bathrooms",
                  "How many bathrooms do you need at minimum?", "minimum",
                  label_fn=lambda v: f"{v}+ bathrooms"),
    AttributeSpec("deposit", "Security deposit", "deposit",
                  "What is the highest security deposit you are comfortable with?", "ceiling",
                  label_fn=_money, step=5000),
]
ATTRIBUTES_BY_KEY: Dict[str, AttributeSpec] = {a.key: a for a in ATTRIBUTES}


# ---------------------------------------------------------------------------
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
    if len(values) < 2:               # one value => nothing to choose, answer is already implied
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
    thresholds = sorted(t for t in thresholds if t < top)   # a limit >= the max would not narrow anything
    if not thresholds:
        thresholds = [distinct[0]]
    options, last_count = [], None
    for t in thresholds:
        crit = Criterion(spec.key, "max", t)
        count = _count(candidates, crit)
        if count == last_count:        # skip redundant limits that filter identically
            continue
        options.append(Option(f"Up to {spec.label_fn(t)}", crit, count))
        last_count = count
    return options


def _minimum_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    values = sorted({getattr(p, spec.key) for p in candidates if getattr(p, spec.key, 0) > 0})
    if len(values) < 2:
        return []
    options = []
    for v in values[1:]:               # the smallest value would match everything
        crit = Criterion(spec.key, "min", v)
        options.append(Option(spec.label_fn(v), crit, _count(candidates, crit)))
    return options


def _flag_options(spec: AttributeSpec, candidates: List[Property]) -> List[Option]:
    flags = {bool(getattr(p, spec.key)) for p in candidates}
    if flags != {True, False}:         # all yes or all no => question is pointless
        return []
    crit = Criterion(spec.key, "is_true")
    return [Option(spec.flag_label, crit, _count(candidates, crit))]


_BUILDERS = {
    "category": _category_options,
    "ceiling": _ceiling_options,
    "minimum": _minimum_options,
    "flag": _flag_options,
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