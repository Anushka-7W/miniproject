"""Decides WHICH question to ask next.

Deterministic code works out which questions are still askable and what their options
are (from the remaining properties). The LLM only chooses among those candidates (and
may phrase the question). It receives aggregate statistics and the client's own
selections - never property records or any confidential field.
"""
import json
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import config
from app import llm
from app.attributes import ATTRIBUTES_BY_KEY, Option, askable_attributes
from app.models import Answer, Property


@dataclass
class Question:
    key: str
    topic: str
    text: str
    options: List[Option]
    chosen_by: str          # "llm" or "rules"


_PENALTY = {"multi": 0.4, "flag": 0.1}   # optional-extras questions are asked after the core ones


def _narrowing(options: List[Option], n: int) -> float:
    """Typical share of the remaining properties left after answering (lower = narrows more)."""
    return (sum(o.count for o in options) / len(options)) / n


def _rank(askable: Dict[str, List[Option]], n: int) -> List[str]:
    order = list(askable)

    def score(k: str) -> float:
        return _narrowing(askable[k], n) + _PENALTY.get(ATTRIBUTES_BY_KEY[k].kind, 0.0)

    return sorted(askable, key=lambda k: (score(k), order.index(k)))


def _clean_question(text) -> Optional[str]:
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    if not (5 <= len(text) <= 120) or re.search(r"\d", text):   # no invented numbers
        return None
    return text


def _ask_llm(n: int, answers: List[Answer], askable: Dict[str, List[Option]],
             may_stop: bool) -> Optional[Tuple[str, Optional[str]]]:
    system = (
        "You are the question planner for a rental property agency's customer intake. "
        "Choose which ONE multiple-choice question to ask a prospective tenant next. "
        "You get the preferences chosen so far, how many properties still match, and the candidate "
        "questions (all derived from the remaining properties). Pick the candidate that will most help "
        "find the right home: prefer questions that narrow the list meaningfully and matter given the "
        "earlier choices. If may_stop is true and the list is already short enough, you may answer STOP. "
        'Reply ONLY with JSON: {"attribute": "<an attribute from candidate_questions, or STOP>", '
        '"question": "<short friendly question, max 15 words, no numbers, no place names>"}. '
        "Never invent attributes, options, places, prices or amenities; answer options are generated "
        "separately from real data."
    )
    payload = {
        "preferences_so_far": [{"topic": a.topic, "answer": a.label} for a in answers],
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


def plan_next_question(candidates: List[Property], answers: List[Answer]) -> Optional[Question]:
    """Returns the next Question, or None when enough has been gathered."""
    n, asked = len(candidates), len(answers)
    if n == 0 or asked >= config.MAX_QUESTIONS:
        return None
    if n <= config.STOP_AT_REMAINING and asked >= config.MIN_QUESTIONS:
        return None

    askable = askable_attributes(candidates, {a.key for a in answers})
    if not askable:
        return None

    ranked = _rank(askable, n)
    key, text, chosen_by = ranked[0], None, "rules"

    if len(askable) > 1 and llm.llm_available():
        may_stop = asked >= config.MIN_QUESTIONS and n <= config.STOP_AT_REMAINING * 2
        decision = _ask_llm(n, answers, askable, may_stop)
        if decision is not None:
            if decision[0] == "STOP":
                return None
            key, text, chosen_by = decision[0], decision[1], "llm"

    spec = ATTRIBUTES_BY_KEY[key]
    return Question(key=key, topic=spec.label, text=text or spec.question,
                    options=askable[key], chosen_by=chosen_by)