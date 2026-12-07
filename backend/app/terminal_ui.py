import sys
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional


@dataclass
class MenuItem:
    label: str
    value: Any
    kind: str = "option"      # option | skip | back


class BaseTerminal:
    def say(self, text: str = "") -> None:
        print(text)

    def heading(self, text: str) -> None:
        print("\n" + "=" * 72 + f"\n {text}\n" + "=" * 72)

    def choose(self, question: str, items: List[MenuItem], searchable: bool = False):
        raise NotImplementedError

    def ask_text(self, prompt: str, validate: Optional[Callable[[str], Any]] = None) -> str:
        raise NotImplementedError

    def confirm(self, question: str) -> bool:
        raise NotImplementedError

    def show_cards(self, payload: Dict[str, Any]) -> None:
        print("\n" + payload["message"])
        for c in payload["cards"]:
            print(f"\n  #{c['position']}  {c['title']}")
            for row in c["details"]:
                print(f"      {row['label']}: {row['value']}")
            if c["highlights"]:
                print("      + " + "; ".join(c["highlights"]))
            if c["tradeoffs"]:
                print("      ~ " + "; ".join(c["tradeoffs"]))


class PlainTerminal(BaseTerminal):
    def choose(self, question, items, searchable=False):
        shown = items
        while True:
            print(f"\n{question}")
            for i, it in enumerate(shown, 1):
                print(f"  {i}. {it.label}")
            hint = " (or type text to filter)" if searchable else ""
            raw = input(f"Choose 1-{len(shown)}{hint}: ").strip()
            if raw.isdigit() and 1 <= int(raw) <= len(shown):
                return shown[int(raw) - 1].value
            if searchable and raw:
                found = [it for it in items if raw.lower() in it.label.lower() or it.kind != "option"]
                shown = found if len(found) > 0 else items
            else:
                shown = items

    def ask_text(self, prompt, validate=None):
        while True:
            text = input(f"{prompt}: ")
            result = validate(text) if validate else True
            if result is True:
                return text
            print(result)

    def confirm(self, question):
        return input(f"{question} [y/n]: ").strip().lower().startswith("y")


class QuestionaryTerminal(PlainTerminal):
    def __init__(self):
        import questionary
        self.q = questionary

    def _need(self, value):
        if value is None:
            raise KeyboardInterrupt
        return value

    def choose(self, question, items, searchable=False):
        choices = [self.q.Choice(title=it.label, value=i) for i, it in enumerate(items)]
        idx = self._need(self.q.select(question, choices=choices, use_search_filter=searchable,
                                       use_jk_keys=not searchable).ask())
        return items[idx].value

    def ask_text(self, prompt, validate=None):
        return self._need(self.q.text(prompt, validate=validate).ask()) or ""

    def confirm(self, question):
        return bool(self._need(self.q.confirm(question, default=False).ask()))


class ScriptedTerminal(PlainTerminal):
    """Non-interactive UI for --demo. picks = label fragments to choose (each used once)."""

    def __init__(self, picks: List[str], comment: str):
        self.picks, self.comment = list(picks), comment

    def choose(self, question, items, searchable=False):
        print(f"\n{question}")
        options = [it for it in items if it.kind == "option"]
        for pick in list(self.picks):
            for it in options:
                if pick.lower() in it.label.lower():
                    self.picks.remove(pick)
                    print(f"  > {it.label}")
                    return it.value
        print(f"  > {options[0].label}")
        return options[0].value

    def ask_text(self, prompt, validate=None):
        print(f"{prompt}: {self.comment}")
        return self.comment

    def confirm(self, question):
        print(question + " [auto-yes]")
        return True


def make_terminal(plain: bool = False) -> BaseTerminal:
    if plain or not sys.stdin.isatty():
        return PlainTerminal()
    try:
        return QuestionaryTerminal()
    except ImportError:
        return PlainTerminal()