import argparse
import json
import sys

import config
from app import llm, store
from app.agent import LeadAgent
from app.data_loader import build_catalog, load_properties
from app.models import Customer
from app.pipeline import recommendable
from app.terminal_ui import ScriptedTerminal, make_terminal

DEMO_SCENARIOS = [
    {   # menu choices + a comment with typos and a metro/parking/timeline request
        "customer": Customer("Rahul Sharma", "+91 99000 11111"),
        "picks": ["Indiranagar", "2 BHK", "Semi-Furnished"],
        "comment": "need 2bhk with car parking, close to indranagar metro, moving nxt month",
    },
    {   # vague budget flexibility + ambiguous 'flat' + pets -> flagged for admin review
        "customer": Customer("Ananya Gupta", "+91 99000 22222"),
        "picks": ["Domlur", "3 BHK"],
        "comment": "need a flat near metrro, shud be pet frendly, budget can go lil higher if its gud",
    },
    {   # comment skipped
        "customer": Customer("Vikram Rao", "+91 99000 33333"),
        "picks": ["Thippasandra"],
        "comment": "",
    },
]


def reset_state() -> None:
    for f in (config.RUNTIME_STATE_JSON, config.LEADS_LOG, config.OUTBOX_LOG):
        if f.exists():
            f.unlink()
    store.clear_enquiries()
    print("Runtime state reset (agent workloads back to seed values, enquiries cleared).")


def _finish(state, as_json: bool) -> None:
    if as_json and state.recommendations:
        print(json.dumps(state.recommendations, indent=2, ensure_ascii=False))


def run_demo(pool, catalog, debug: bool, as_json: bool) -> None:
    for i, sc in enumerate(DEMO_SCENARIOS, 1):
        print("\n" + "=" * 78 + f"\n DEMO SCENARIO {i}: {sc['customer'].name}\n" + "=" * 78)
        ui = ScriptedTerminal(sc["picks"], sc["comment"])
        agent = LeadAgent(pool, catalog, ui, ui.confirm, debug=debug)
        _finish(agent.run(sc["customer"]), as_json)


def run_interactive(pool, catalog, plain: bool, debug: bool, auto_approve: bool, as_json: bool) -> None:
    ui = make_terminal(plain)
    ui.heading("New customer enquiry")
    name = ""
    while not name.strip():
        name = ui.ask_text("Customer name", validate=lambda t: True if t.strip() else "Name is required.")
    phone = ui.ask_text("Customer phone",
                        validate=lambda t: True if not t.strip() or 7 <= len(t.strip()) <= 20 else "Enter a valid phone.")

    def approve(q: str) -> bool:
        if auto_approve:
            ui.say(q + " [auto-yes]")
            return True
        return ui.confirm(q)

    agent = LeadAgent(pool, catalog, ui, approve, debug=debug)
    _finish(agent.run(Customer(name.strip(), phone.strip() or "+91 00000 00000")), as_json)


def main() -> int:
    parser = argparse.ArgumentParser(description="Smart Real Estate Lead Management - terminal app")
    parser.add_argument("--demo", action="store_true", help="run scripted demo scenarios")
    parser.add_argument("--auto-approve", action="store_true", help="skip admin approval prompt")
    parser.add_argument("--reset", action="store_true", help="reset agent workloads, logs and enquiries")
    parser.add_argument("--plain", action="store_true", help="plain numbered menus instead of arrow-key menus")
    parser.add_argument("--debug", action="store_true", help="show planner decisions")
    parser.add_argument("--json", action="store_true", help="also print the client-safe recommendation payload")
    args = parser.parse_args()

    store.init_db()
    if args.reset:
        reset_state()
        if not args.demo:
            return 0

    properties, warnings = load_properties(config.PROPERTIES_CSV)
    for w in warnings[:20]:
        print("[data warning]", w)
    pool = recommendable(properties)
    catalog = build_catalog(pool)
    print(f"Loaded {len(properties)} properties ({len(pool)} available for recommendation) "
          f"across {len(catalog['locations'])} localities.")
    print(f"LLM mode: {'Groq' if llm.llm_available() else 'FALLBACK (no GROQ_API_KEY found)'}")

    try:
        if args.demo:
            run_demo(pool, catalog, args.debug, args.json)
        else:
            run_interactive(pool, catalog, args.plain, args.debug, args.auto_approve, args.json)
    except KeyboardInterrupt:
        print("\nCancelled.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())