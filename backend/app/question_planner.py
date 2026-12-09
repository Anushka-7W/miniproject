"""Decides WHICH question to ask next, guaranteeing at least config.MIN_QUESTIONS questions.

Order:
  1. Location   (required, filters)
  2. Bedrooms   (required, filters)
  3. Rent       (filters; ranges in multiples of Rs.5,000; can be skipped)
  4. Dynamic questions about flexible preferences (property type, furnishing, pets, parking,
     amenities, ...). These RANK homes and never remove them.
  5. Last resort: profile questions (move-in date, household, lease length) for the agent.

The LLM may only choose among the flexible-preference questions and phrase the question.
"""
import json
import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import config
from app import llm
from app.attributes import ATTRIBUTES, ATTRIBUTES_BY_KEY, Option, askable_attributes, build_options
from app.filtering import matches
from app.models import Answer, Criterion, Property

RENT_STEP = 5000          # rent ranges are multiples of this
MAX_RENT_OPTIONS = 8      # keep the menu short; ranges are thinned evenly beyond this


@dataclass
class Question:
    key: str
    topic: str
    text: str
    options: List[Option]
    chosen_by: str            # "llm" or "rules"
    mode: str = "filter"      # filter | preference | profile
    required: bool = False    # required questions cannot be skipped


PROFILE_QUESTIONS = [
    ("move_in", "Move-in timeline", "When would you like to move in?",
     ["Immediately", "Within 2 weeks", "Within a month", "In 1-3 months", "Just exploring"]),
    ("household", "Household", "Who will be living in the home?",
     ["Just me", "Couple", "Family with children", "Friends / flatmates"]),
    ("lease_term", "Lease length", "How long do you plan to stay?",
     ["Less than 11 months", "11 months", "1-2 years", "More than 2 years"]),
]

_PENALTY = {"multi": 0.25, "flag": 0.1}


# ---------------------------------------------------------------------------
# Finding the core attributes (by the filter they produce)
# ---------------------------------------------------------------------------
_SPEC_CACHE: Dict[str, Optional[str]] = {}


def _spec_key_for(criterion_key: str, pool: List[Property]) -> Optional[str]:
    """Key of the attribute whose options all filter on `criterion_key`, or None."""
    if criterion_key in _SPEC_CACHE:
        return _SPEC_CACHE[criterion_key]
    found = None
    if len(pool) >= 2:
        for spec in ATTRIBUTES:
            try:
                opts = build_options(spec, pool)
            except Exception:
                continue
            if opts and all(o.criterion is not None and o.criterion.key == criterion_key for o in opts):
                found = spec.key
                break
        _SPEC_CACHE[criterion_key] = found
    return found


def _core_options(spec, candidates: List[Property], pool: List[Property]) -> List[Option]:
    """Options from the remaining homes. If they offer no real choice (fewer than 2), offer
    every value in the dataset instead, with counts for the remaining homes, so the client
    can state what they really need even if nothing matches."""
    opts = build_options(spec, candidates) if len(candidates) >= 2 else []
    if len(opts) >= 2:
        return opts
    base = build_options(spec, pool) if len(pool) >= 2 else []
    if not base:
        return opts
    return [Option(o.label, o.criterion, sum(1 for p in candidates if matches(p, o.criterion)))
            for o in base]


def _core_question(criterion_key: str, text: Optional[str], candidates: List[Property],
                   pool: List[Property], answered: set, required: bool) -> Optional[Question]:
    key = _spec_key_for(criterion_key, pool)
    if not key or key in answered:
        return None
    spec = ATTRIBUTES_BY_KEY[key]
    options = _core_options(spec, candidates, pool)
    if not options:
        return None
    return Question(key=key, topic=spec.label, text=text or spec.question, options=options,
                    chosen_by="rules", mode="filter", required=required)


def _rent_options(candidates: List[Property]) -> List[Option]:
    """'Up to Rs.X' ranges where X is a multiple of RENT_STEP. Only ranges that change the
    number of homes are kept, so every option narrows the list."""
    rents = sorted(p.rent for p in candidates if p.rent)
    if not rents:
        return []
    lo = math.ceil(rents[0] / RENT_STEP) * RENT_STEP
    hi = math.ceil(rents[-1] / RENT_STEP) * RENT_STEP
    seen_counts = set()
    options: List[Option] = []
    for ceiling in range(lo, hi + 1, RENT_STEP):
        count = sum(1 for r in rents if r <= ceiling)
        if count == 0 or count in seen_counts:
            continue
        seen_counts.add(count)
        options.append(Option(f"Up to Rs.{ceiling:,}", Criterion("rent", "max", ceiling), count))
    if len(options) > MAX_RENT_OPTIONS:
        last = len(options) - 1
        idx = sorted({round(i * last / (MAX_RENT_OPTIONS - 1)) for i in range(MAX_RENT_OPTIONS)})
        options = [options[i] for i in idx]
    return options


def _rent_question(candidates: List[Property], pool: List[Property], answered: set) -> Optional[Question]:
    key = _spec_key_for("rent", pool)
    if not key or key in answered:
        return None
    options = _rent_options(candidates)
    if len(options) < 2:
        return None
    spec = ATTRIBUTES_BY_KEY[key]
    return Question(key=key, topic=spec.label, text="What is your monthly budget?",
                    options=options, chosen_by="rules", mode="filter", required=False)


# ---------------------------------------------------------------------------
# Dynamic questions about flexible preferences (rank only)
# ---------------------------------------------------------------------------
def _narrowing(options: List[Option], n: int) -> float:
    return (sum(o.count for o in options) / len(options)) / n


def _rank(askable: Dict[str, List[Option]], n: int) -> List[str]:
    """Prefer questions that split the remaining homes most evenly (most useful for ranking)."""
    order = list(askable)

    def score(k: str) -> float:
        return abs(_narrowing(askable[k], n) - config.TARGET_SHARE) + _PENALTY.get(ATTRIBUTES_BY_KEY[k].kind, 0.0)

    return sorted(askable, key=lambda k: (score(k), order.index(k)))


def _clean_question(text) -> Optional[str]:
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    if not (5 <= len(text) <= 120) or re.search(r"\d", text):
        return None
    return text


def _ask_llm(n: int, answers: List[Answer], askable: Dict[str, List[Option]],
             may_stop: bool) -> Optional[Tuple[str, Optional[str]]]:
    system = (
        "You are the question planner for a rental property agency's customer intake. "
        "The tenant has already chosen location, bedrooms and budget. Now choose which ONE "
        "multiple-choice question to ask next about a flexible preference. These answers only help "
        "rank homes; nothing is ruled out. Pick the question that best helps choose between the "
        "remaining homes and matters given the earlier choices. "
        f"At least {config.MIN_QUESTIONS} questions are asked in total. "
        "If may_stop is true you may answer STOP. "
        'Reply ONLY with JSON: {"attribute": "<an attribute from candidate_questions, or STOP>", '
        '"question": "<short friendly question, max 15 words, no numbers, no place names>"}. '
        "Never invent attributes, options, places, prices or amenities; answer options are generated "
        "separately from real data."
    )
    payload = {
        "preferences_so_far": [{"topic": a.topic, "answer": a.label} for a in answers],
        "questions_asked": len(answers),
        "minimum_questions": config.MIN_QUESTIONS,
        "matching_properties": n,
        "candidate_questions": [
            {"attribute": key,
             "topic": ATTRIBUTES_BY_KEY[key].label,
             "number_of_choices": len(opts),
             "typical_share_of_homes_per_choice_pct": round(_narrowing(opts, n) * 100)}
            for key, opts in askable.items()
        ],
        "may_stop": may_stop,
    }
    data = llm.chat_json(system, json.dumps(payload))
    if not data:
        return None
    attribute = data.get("attribute")
    if attribute == "STOP" and may_stop:
        return "STOP", None
    if attribute in askable:
        return attribute, _clean_question(data.get("question"))
    return None


def _as_preference(spec, opts: List[Option], text: str, chosen_by: str) -> Question:
    options = [Option("Yes, I'd prefer that" if spec.kind == "flag" else o.label, o.criterion, o.count)
               for o in opts]
    return Question(key=spec.key, topic=spec.label, text=text, options=options,
                    chosen_by=chosen_by, mode="preference", required=False)


def _adaptive_question(n: int, answers: List[Answer], askable: Dict[str, List[Option]],
                       may_stop: bool) -> Optional[Question]:
    ranked = _rank(askable, n)
    key, text, chosen_by = ranked[0], None, "rules"
    if len(askable) > 1 and llm.llm_available():
        decision = _ask_llm(n, answers, askable, may_stop)
        if decision is not None:
            if decision[0] == "STOP":
                return None
            key, text, chosen_by = decision[0], decision[1], "llm"
    spec = ATTRIBUTES_BY_KEY[key]
    return _as_preference(spec, askable[key], text or spec.question, chosen_by)


def _preference_question(candidates: List[Property], pool: List[Property],
                         excluded: set) -> Optional[Question]:
    """Fallback when the remaining homes show no variation: options come from the whole dataset."""
    found = []
    for idx, spec in enumerate(ATTRIBUTES):
        if spec.key in excluded or spec.client_field not in config.CLIENT_APPROVED_FIELDS:
            continue
        opts, from_candidates = (build_options(spec, candidates) if len(candidates) >= 2 else []), True
        if not opts:
            opts, from_candidates = (build_options(spec, pool) if pool else []), False
        if opts:
            found.append((0 if from_candidates else 1, idx, spec, opts))
    if not found:
        return None
    found.sort(key=lambda t: (t[0], t[1]))
    _, _, spec, opts = found[0]
    counted = [Option(o.label, o.criterion, sum(1 for p in candidates if matches(p, o.criterion))) for o in opts]
    return _as_preference(spec, counted, spec.question, "rules")


def _profile_question(answered: set) -> Optional[Question]:
    for key, topic, text, labels in PROFILE_QUESTIONS:
        if key not in answered:
            return Question(key=key, topic=topic, text=text,
                            options=[Option(label, None, 0) for label in labels],
                            chosen_by="rules", mode="profile", required=False)
    return None


# ---------------------------------------------------------------------------
def plan_next_question(candidates: List[Property], answers: List[Answer],
                       pool: Optional[List[Property]] = None) -> Optional[Question]:
    """Returns the next Question, or None when enough has been gathered.
    Order: location -> bedrooms -> rent -> dynamic preference questions."""
    pool = pool if pool is not None else candidates
    n, asked = len(candidates), len(answers)
    if n == 0 or asked >= config.MAX_QUESTIONS:
        return None                     # nothing matches: no point asking more
    answered = {a.key for a in answers}

    # Core questions (decided by answered keys, so Back works)
    q = (_core_question("location", None, candidates, pool, answered, required=True)
         or _core_question("bedrooms", None, candidates, pool, answered, required=True)
         or _rent_question(candidates, pool, answered))
    if q is not None:
        return q

    core_keys = {k for k in (_spec_key_for("location", pool), _spec_key_for("bedrooms", pool),
                             _spec_key_for("rent", pool)) if k}
    excluded = answered | core_keys
    askable = askable_attributes(candidates, excluded) if n >= 2 else {}

    if asked >= config.MIN_QUESTIONS:
        if n <= config.STOP_AT_REMAINING or not askable:
            return None
        return _adaptive_question(n, answers, askable, may_stop=n <= config.STOP_AT_REMAINING * 2)

    if askable:
        return _adaptive_question(n, answers, askable, may_stop=False)
    return _preference_question(candidates, pool, excluded) or _profile_question(answered)