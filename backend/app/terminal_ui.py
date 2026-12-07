"""All terminal interaction lives here (menus, prompts, card rendering)."""
import sys
import textwrap
import time
from dataclasses import dataclass
from typing import Any, Callable, List, Optional

import config


class UserAbort(Exception):
    """Raised when the user cancels (Ctrl+C / Ctrl+D)."""


@dataclass
class MenuItem:
    label: str
    value: Any
    kind: str = "option"      # "option" | "skip" | "back"


def render_card(card: dict, width: int = 54) -> str:
    inner = width - 4

    def row(text: str = "") -> List[str]:
        return ["│ " + line.ljust(inner) + " │" for line in (textwrap.wrap(text, inner) or [""])]

    lines = ["┌" + "─" * (width - 2) + "┐"]
    lines += row(f"Option {card['position']} of {card['total']}")
    lines.append("├" + "─" * (width - 2) + "┤")
    lines += row(card["title"])
    if card.get("subtitle"):
        lines += row(card["subtitle"])
    lines += row()
    for d in card.get("details", []):
        lines += row(f"{d['label']}: {d['value']}")
    if card.get("highlights"):
        lines += row()
        for h in card["highlights"]:
            lines += row(f"+ {h}")
    lines.append("└" + "─" * (width - 2) + "┘")
    return "\n".join(lines)


class BaseTerminal:
    card_delay = 0.0

    # --- output ---
    def say(self, text: str = "") -> None:
        print(text)

    def heading(self, text: str) -> None:
        print(f"\n=== {text} ===")

    def show_cards(self, payload: dict) -> None:
        self.say()
        self.say(payload["message"])
        for card in payload["cards"]:
            if self.card_delay:
                time.sleep(self.card_delay)
            self.say()
            self.say(render_card(card))

    # --- input (implemented by subclasses) ---
    def ask_text(self, prompt: str, validate: Optional[Callable[[str], Any]] = None) -> str:
        raise NotImplementedError

    def choose(self, question: str, items: List[MenuItem], searchable: bool = False) -> Any:
        raise NotImplementedError

    def confirm(self, question: str) -> bool:
        raise NotImplementedError


class InteractiveTerminal(BaseTerminal):
    """Arrow-key menus with type-to-search, built on questionary."""

    def __init__(self) -> None:
        import questionary                       # ImportError is handled by create_terminal()
        self.q = questionary
        self.style = questionary.Style([
            ("qmark", "fg:#5f87ff bold"),
            ("question", "bold"),
            ("pointer", "fg:#5f87ff bold"),
            ("highlighted", "fg:#5f87ff bold"),
            ("answer", "fg:#5faf5f bold"),
        ])
        self.card_delay = config.CARD_REVEAL_DELAY_MS / 1000.0

    def ask_text(self, prompt, validate=None):
        answer = self.q.text(prompt, validate=validate, style=self.style).ask()
        if answer is None:
            raise UserAbort()
        return answer.strip()

    def choose(self, question, items, searchable=False):
        choices = [self.q.Choice(title=item.label, value=str(i)) for i, item in enumerate(items)]
        instruction = ("(type to search, ↑/↓ to move, Enter to select)" if searchable
                       else "(↑/↓ to move, Enter to select)")
        answer = self.q.select(
            question,
            choices=choices,
            instruction=instruction,
            use_search_filter=searchable,
            use_jk_keys=False,
            style=self.style,
        ).ask()
        if answer is None:
            raise UserAbort()
        return items[int(answer)].value

    def confirm(self, question):
        answer = self.q.confirm(question, default=False, style=self.style).ask()
        if answer is None:
            raise UserAbort()
        return bool(answer)


class PlainTerminal(BaseTerminal):
    """Numbered-menu fallback for non-interactive shells or when questionary is missing."""

    @staticmethod
    def _input(prompt: str) -> str:
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            raise UserAbort()

    def ask_text(self, prompt, validate=None):
        while True:
            value = self._input(f"{prompt}: ").strip()
            result = validate(value) if validate else True
            if result is True:
                return value
            print(f"  {result}")

    def choose(self, question, items, searchable=False):
        view = items
        while True:
            print(f"\n{question}")
            for i, item in enumerate(view, 1):
                print(f"  {i}. {item.label}")
            hint = "Enter a number" + (" or type text to search" if searchable else "")
            raw = self._input(f"{hint}: ").strip()
            if raw.isdigit() and 1 <= int(raw) <= len(view):
                return view[int(raw) - 1].value
            if not raw:
                view = items
            elif searchable and not raw.isdigit():
                hits = [it for it in items if raw.lower() in it.label.lower()]
                if hits:
                    view = hits
                else:
                    print("  No options match that text.")
            else:
                print("  Please enter one of the numbers shown.")

    def confirm(self, question):
        while True:
            raw = self._input(f"{question} [y/n]: ").strip().lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False


class ScriptedTerminal(BaseTerminal):
    """Used by --demo: always picks the first real option, auto-approves."""

    def ask_text(self, prompt, validate=None):
        value = "Demo Customer" if "name" in prompt.lower() else "+91 99000 11111"
        print(f"{prompt}: {value}")
        return value

    def choose(self, question, items, searchable=False):
        pick = next((it for it in items if it.kind == "option"), items[0])
        print(f"\n{question}\n  > {pick.label}")
        return pick.value

    def confirm(self, question):
        print(f"{question} [auto-yes]")
        return True


def create_terminal(plain: bool = False, scripted: bool = False) -> BaseTerminal:
    if scripted:
        return ScriptedTerminal()
    if plain or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return PlainTerminal()
    try:
        return InteractiveTerminal()
    except ImportError:
        print('(questionary is not installed - using numbered menus. Install with: pip install "questionary>=2.0.1")')
        return PlainTerminal()