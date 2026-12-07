"""Runs the adaptive, menu-driven preference interview (terminal + planner + filtering)."""
from typing import List

import config
from app import filtering
from app.models import Answer, Property
from app.question_planner import Question, plan_next_question
from app.terminal_ui import BaseTerminal, MenuItem

_SKIP = object()
_BACK = object()


def _homes(n: int) -> str:
    return "home" if n == 1 else "homes"


class PreferenceInterview:
    def __init__(self, ui: BaseTerminal, properties: List[Property], debug: bool = False):
        self.ui = ui
        self.properties = properties
        self.debug = debug

    def run(self, answers: List[Answer]) -> List[Answer]:
        """Asks questions until the planner says enough. Returns the final answers."""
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

            picked = self._ask(question, can_go_back=bool(answers))
            if picked is _BACK:
                if answers:
                    answers.pop()
            elif picked is _SKIP:
                answers.append(Answer(question.key, question.topic, question.text,
                                      "No preference", None))
            else:
                answers.append(Answer(question.key, question.topic, question.text,
                                      picked.label, picked.criterion))

    def _ask(self, question: Question, can_go_back: bool):
        items = [
            MenuItem(f"{o.label}  ({o.count} {_homes(o.count)})", o, "option")
            for o in question.options
        ]
        items.append(MenuItem("No preference - skip this question", _SKIP, "skip"))
        if can_go_back:
            items.append(MenuItem("<- Go back to the previous question", _BACK, "back"))
        searchable = len(question.options) > config.SEARCH_THRESHOLD
        return self.ui.choose(question.text, items, searchable=searchable)