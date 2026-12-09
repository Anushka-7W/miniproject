"""Runs the adaptive, menu-driven preference interview.
`apply_choice` is shared by the terminal flow and the client API."""
from typing import Callable, List, Optional

import config
from app import filtering
from app.models import Answer, Property, NO_PREFERENCE, now_iso
from app.question_planner import Question, plan_next_question
from app.terminal_ui import BaseTerminal, MenuItem

SKIP = "__skip__"
BACK = "__back__"


def _homes(n: int) -> str:
    return "home" if n == 1 else "homes"


def apply_choice(properties: List[Property], answers: List[Answer],
                 question: Optional[Question], choice) -> None:
    """choice is an Option, SKIP or BACK. Only filter-mode answers narrow the list."""
    if isinstance(choice, str) and choice == BACK:
        if answers:
            answers.pop()
        return
    mode = getattr(question, "mode", "filter")
    before = filtering.filter_by_answers(properties, answers)
    if isinstance(choice, str) and choice == SKIP:
        ans = Answer(question.key, question.topic, question.text, NO_PREFERENCE, None)
        after = before
    else:
        ans = Answer(question.key, question.topic, question.text, choice.label, choice.criterion)
        if mode == "filter" and choice.criterion is not None:
            after = filtering.apply_criteria(before, [choice.criterion])
        else:
            after = before
    kept = {p.number for p in after}
    ans.mode = mode
    ans.chosen_by = question.chosen_by
    ans.candidates_before = len(before)
    ans.candidates_after = len(after)
    ans.options_shown = [{"label": o.label, "count": o.count} for o in question.options]
    ans.excluded = [p.number for p in before if p.number not in kept][:30]
    ans.asked_at = now_iso()
    answers.append(ans)


def option_text(option, mode: str) -> str:
    if mode == "filter":
        return f"{option.label}  ({option.count} {_homes(option.count)})"
    if mode == "preference" and option.count:
        return f"{option.label}  ({option.count} of your matches)"
    return option.label


class PreferenceInterview:
    def __init__(self, ui: BaseTerminal, properties: List[Property], debug: bool = False,
                 on_change: Optional[Callable[[], None]] = None):
        self.ui = ui
        self.properties = properties
        self.debug = debug
        self.on_change = on_change

    def run(self, answers: List[Answer]) -> List[Answer]:
        while True:
            candidates = filtering.filter_by_answers(self.properties, answers)
            question = plan_next_question(candidates, answers, self.properties)
            if question is None:
                return answers

            if self.debug:
                self.ui.say(f"  [debug] next: {question.key} ({question.mode}, chosen by {question.chosen_by}, "
                            f"required={question.required}), {len(candidates)} candidates")
            if not answers:
                self.ui.say(f"\nWe have {len(candidates)} {_homes(len(candidates))} to choose from.")
            elif question.mode == "filter":
                self.ui.say(f"\n{len(candidates)} {_homes(len(candidates))} match so far.")
            else:
                self.ui.say(f"\n{len(candidates)} {_homes(len(candidates))} match. "
                            "A few quick questions to fine-tune your shortlist.")

            choice = self._ask(question, can_go_back=bool(answers))
            apply_choice(self.properties, answers, question, choice)
            if self.on_change:
                self.on_change()

    def _ask(self, question: Question, can_go_back: bool):
        items = [MenuItem(option_text(o, question.mode), o, "option") for o in question.options]
        if not question.required:
            items.append(MenuItem("No preference - skip this question", SKIP, "skip"))
        if can_go_back:
            items.append(MenuItem("<- Go back to the previous question", BACK, "back"))
        searchable = len(question.options) > config.SEARCH_THRESHOLD
        return self.ui.choose(question.text, items, searchable=searchable)