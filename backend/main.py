import argparse
import sys

from config import PROPERTIES_CSV, RUNTIME_STATE_JSON, LEADS_LOG, OUTBOX_LOG
from app.data_loader import load_properties, known_locations
from app.agent import LeadAgent
from app.models import Customer
from app import llm

DEMO_SCENARIOS = [
    {   # follow-ups needed, perfect-ish match
        "customer": Customer("Rahul Sharma", "+91 99000 11111"),
        "first": "Hi, I'm looking for a 2 BHK in Whitefield, I have a dog",
        "replies": ["around 25k per month"],
    },
    {   # tight budget -> shows trade-offs / alternatives, uses lowest-load agent (now changed)
        "customer": Customer("Ananya Gupta", "+91 99000 22222"),
        "first": "Need a 3 BHK furnished flat in Koramangala, budget 35000",
        "replies": [],
    },
]


def reset_state():
    for f in (RUNTIME_STATE_JSON, LEADS_LOG, OUTBOX_LOG):
        if f.exists():
            f.unlink()
    print("Runtime state reset (agent workloads back to seed values).")


def run_demo(agent_factory):
    for i, sc in enumerate(DEMO_SCENARIOS, 1):
        print("\n" + "=" * 78)
        print(f" DEMO SCENARIO {i}: {sc['customer'].name}")
        print("=" * 78)
        replies = list(sc["replies"])

        def scripted_input(prompt: str) -> str:
            reply = replies.pop(0) if replies else "no preference"
            print(prompt + reply)
            return reply

        agent = agent_factory(scripted_input, lambda q: (print(q + " [auto-yes]") or True))
        agent.run(sc["customer"], sc["first"])


def run_interactive(agent_factory, auto_approve: bool):
    print("\n--- New customer enquiry ---")
    name = input("Customer name: ").strip() or "Customer"
    phone = input("Customer phone: ").strip() or "+91 00000 00000"
    first = input("Customer message (e.g. '2BHK in Whitefield under 30k'): ").strip()

    def approve(q: str) -> bool:
        if auto_approve:
            print(q + " [auto-yes]")
            return True
        return input(q + " [y/n]: ").strip().lower().startswith("y")

    agent = agent_factory(lambda p: input(p), approve)
    agent.run(Customer(name, phone), first)


def main():
    parser = argparse.ArgumentParser(description="Smart Real Estate Lead Management - backend prototype")
    parser.add_argument("--demo", action="store_true", help="run scripted demo scenarios")
    parser.add_argument("--auto-approve", action="store_true", help="skip admin approval prompt")
    parser.add_argument("--reset", action="store_true", help="reset agent workloads and logs")
    args = parser.parse_args()

    if args.reset:
        reset_state()
        if not (args.demo or True):
            return

    properties = load_properties(PROPERTIES_CSV)
    locations = known_locations(properties)
    print(f"Loaded {len(properties)} properties across {len(locations)} locations.")
    print(f"LLM mode: {'Groq' if llm.llm_available() else 'FALLBACK (no GROQ_API_KEY found)'}")

    def agent_factory(get_input, approve_fn):
        return LeadAgent(properties, locations, get_input, approve_fn)

    if args.demo:
        run_demo(agent_factory)
    else:
        run_interactive(agent_factory, args.auto_approve)


if __name__ == "__main__":
    sys.exit(main())