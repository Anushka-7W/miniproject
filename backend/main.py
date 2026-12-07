import argparse
import json
import re
import sys

from config import PROPERTIES_CSV, RUNTIME_STATE_JSON, LEADS_LOG, OUTBOX_LOG
from app import llm
from app.agent import LeadAgent
from app.data_loader import load_properties
from app.models import Customer
from app.terminal_ui import UserAbort, create_terminal


def reset_state() -> None:
    for f in (RUNTIME_STATE_JSON, LEADS_LOG, OUTBOX_LOG):
        if f.exists():
            f.unlink()
    print("Runtime state reset (agent workloads back to seed values).")


def _valid_name(text: str):
    return True if text.strip() else "Please enter a name."


def _valid_phone(text: str):
    return True if len(re.sub(r"\D", "", text)) >= 10 else "Please enter a valid phone number (at least 10 digits)."


def main() -> int:
    parser = argparse.ArgumentParser(description="Smart Real Estate - menu-driven lead management prototype")
    parser.add_argument("--demo", action="store_true", help="scripted run: picks the first option at every menu")
    parser.add_argument("--auto-approve", action="store_true", help="skip the admin approval prompt")
    parser.add_argument("--reset", action="store_true", help="reset agent workloads and logs (exits unless --demo)")
    parser.add_argument("--plain", action="store_true", help="use simple numbered menus instead of arrow-key menus")
    parser.add_argument("--debug", action="store_true", help="show technical trace (planner decisions, LLM mode)")
    parser.add_argument("--json", action="store_true", help="also print the client-safe recommendation payload")
    args = parser.parse_args()

    if args.reset:
        reset_state()
        if not args.demo:
            return 0

    try:
        properties, warnings = load_properties(PROPERTIES_CSV)
    except FileNotFoundError:
        print(f"Property data file not found: {PROPERTIES_CSV}")
        return 1
    for w in warnings:
        print(f"Warning: {w}")
    if not properties:
        print("No usable properties found in the dataset. Nothing to recommend.")
        return 1

    if args.debug:
        print(f"[debug] loaded {len(properties)} properties; "
              f"LLM mode: {'Groq' if llm.llm_available() else 'FALLBACK (no GROQ_API_KEY found)'}")

    ui = create_terminal(plain=args.plain, scripted=args.demo)

    def approve(question: str) -> bool:
        if args.auto_approve or args.demo:
            print(f"{question} [auto-yes]")
            return True
        return ui.confirm(question)

    agent = LeadAgent(properties, ui, approve, debug=args.debug)

    try:
        ui.heading("Welcome - let's find you a home")
        name = ui.ask_text("Your name", validate=_valid_name)
        phone = ui.ask_text("Your phone number", validate=_valid_phone)
        state = agent.run(Customer(name, phone))
    except UserAbort:
        print("\nSession cancelled.")
        return 130

    if args.json and state.recommendations:
        print("\n--- Client-safe recommendation payload (API shape) ---")
        print(json.dumps(state.recommendations, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())