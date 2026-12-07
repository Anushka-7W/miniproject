"""Runs the adaptive, menu-driven preference interview.
`apply_choice` is shared by the terminal flow and the client API."""
from typing import Callable, List, Optional

import config
from app import filtering
from app.models import Answer, Property, now_iso
from app.question_planner import Question, plan_next_question
from app.terminal_ui import BaseTerminal, MenuItem

SKIP = "__skip__"
BACK = "__back__"


def _homes(n: int) -> str:
    return "home" if n == 1 else "homes"


def apply_choice(properties: List[Property], answers: List[Answer],
                 question: Optional[Question], choice) -> None:
    """choice is an Option, SKIP or BACK. Records the full trace of the step on the Answer."""
    if isinstance(choice, str) and choice == BACK:
        if answers:
            answers.pop()
        return
    before = filtering.filter_by_answers(properties, answers)
    if isinstance(choice, str) and choice == SKIP:
        ans = Answer(question.key, question.topic, question.text, "No preference", None)
        after = before
    else:
        ans = Answer(question.key, question.topic, question.text, choice.label, choice.criterion)
        after = filtering.apply_criteria(before, [choice.criterion])
    kept = {p.number for p in after}
    ans.chosen_by = question.chosen_by
    ans.candidates_before = len(before)
    ans.candidates_after = len(after)
    ans.options_shown = [{"label": o.label, "count": o.count} for o in question.options]
    ans.excluded = [p.number for p in before if p.number not in kept][:30]
    ans.asked_at = now_iso()
    answers.append(ans)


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
            question = plan_next_question(candidates, answers)
            if question is None:
                return answers

            if self.debug:
                self.ui.say(f"  [debug] next: {question.key} (chosen by {question.chosen_by}), "
                            f"{len(candidates)} candidates")
            if answers:
                self.ui.say(f"\n{len(candidates)} {_homes(len(candidates))} match so far.")
            else:
                self.ui.say(f"\nWe have {len(candidates)} {_homes(len(candidates))} to choose from.")

            choice = self._ask(question, can_go_back=bool(answers))
            apply_choice(self.properties, answers, question, choice)
            if self.on_change:
                self.on_change()

    def _ask(self, question: Question, can_go_back: bool):
        items = [MenuItem(f"{o.label}  ({o.count} {_homes(o.count)})", o, "option")
                 for o in question.options]
        items.append(MenuItem("No preference - skip this question", SKIP, "skip"))
        if can_go_back:
            items.append(MenuItem("<- Go back to the previous question", BACK, "back"))
        searchable = len(question.options) > config.SEARCH_THRESHOLD
        return self.ui.choose(question.text, items, searchable=searchable)