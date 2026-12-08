"""Decides WHICH question to ask next, guaranteeing at least config.MIN_QUESTIONS questions.

Modes:
  filter     : normal question; the answer narrows the list (options from the remaining homes).
  preference : used once too few homes remain to keep filtering. Options still come from the
               property data, but the answer only RANKS homes, so the list can never empty.
  profile    : last resort (move-in date, household, lease length). Recorded for the agent only.
The LLM may only choose among filter-mode candidates and phrase the question.
"""
import json
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import config
from app import llm
from app.attributes import ATTRIBUTES, ATTRIBUTES_BY_KEY, Option, askable_attributes, build_options
from app.filtering import matches
from app.models import Answer, Property


@dataclass
class Question:
    key: str
    topic: str
    text: str
    options: List[Option]
    chosen_by: str          # "llm" or "rules"
    mode: str = "filter"    # filter | preference | profile


PROFILE_QUESTIONS = [
    ("move_in", "Move-in timeline", "When would you like to move in?",
     ["Immediately", "Within 2 weeks", "Within a month", "In 1-3 months", "Just exploring"]),
    ("household", "Household", "Who will be living in the home?",
     ["Just me", "Couple", "Family with children", "Friends / flatmates"]),
    ("lease_term", "Lease length", "How long do you plan to stay?",
     ["Less than 11 months", "11 months", "1-2 years", "More than 2 years"]),
]

_PENALTY = {"multi": 0.25, "flag": 0.1}   # optional extras after the core questions


def _narrowing(options: List[Option], n: int) -> float:
    """Typical share of the remaining homes left after answering."""
    return (sum(o.count for o in options) / len(options)) / n


def _rank(askable: Dict[str, List[Option]], n: int) -> List[str]:
    """Broad-first: prefer questions that keep roughly TARGET_SHARE of the homes, so the
    funnel lasts long enough to ask the minimum number of questions."""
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
        "Choose which ONE multiple-choice question to ask a prospective tenant next. "
        f"At least {config.MIN_QUESTIONS} questions are asked in total, so ask broad questions first and avoid "
        "questions that would leave only a handful of homes early on (a typical share remaining of 30-70% is "
        "ideal early). Prefer questions that matter given the earlier choices. "
        "If may_stop is true and the list is already short enough, you may answer STOP. "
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
             "typical_share_remaining_after_answer_pct": round(_narrowing(opts, n) * 100)}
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


def _filter_question(n: int, answers: List[Answer], askable: Dict[str, List[Option]],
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
    return Question(key=key, topic=spec.label, text=text or spec.question,
                    options=askable[key], chosen_by=chosen_by, mode="filter")


def _preference_question(candidates: List[Property], pool: List[Property],
                         answered: set) -> Optional[Question]:
    found = []
    for idx, spec in enumerate(ATTRIBUTES):
        if spec.key in answered or spec.client_field not in config.CLIENT_APPROVED_FIELDS:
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
    options = [Option("Yes, I'd prefer that" if spec.kind == "flag" else o.label, o.criterion,
                      sum(1 for p in candidates if matches(p, o.criterion))) for o in opts]
    text = f"{spec.question} (Optional preference - this helps us rank your matches and won't remove any homes.)"
    return Question(key=spec.key, topic=spec.label, text=text, options=options,
                    chosen_by="rules", mode="preference")


def _profile_question(answered: set) -> Optional[Question]:
    for key, topic, text, labels in PROFILE_QUESTIONS:
        if key not in answered:
            return Question(key=key, topic=topic, text=text,
                            options=[Option(label, None, 0) for label in labels],
                            chosen_by="rules", mode="profile")
    return None


def plan_next_question(candidates: List[Property], answers: List[Answer],
                       pool: Optional[List[Property]] = None) -> Optional[Question]:
    """Returns the next Question, or None when enough has been gathered.
    Before MIN_QUESTIONS have been asked it never returns None while any question is possible."""
    pool = pool if pool is not None else candidates
    n, asked = len(candidates), len(answers)
    if asked >= config.MAX_QUESTIONS:
        return None
    answered = {a.key for a in answers}
    filter_askable = askable_attributes(candidates, answered) if n > config.PREFERENCE_MODE_AT else {}

    if asked >= config.MIN_QUESTIONS:
        if n <= config.STOP_AT_REMAINING or not filter_askable:
            return None
        may_stop = n <= config.STOP_AT_REMAINING * 2
        return _filter_question(n, answers, filter_askable, may_stop)

    if filter_askable:
        return _filter_question(n, answers, filter_askable, may_stop=False)
    return _preference_question(candidates, pool, answered) or _profile_question(answered)