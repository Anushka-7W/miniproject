import json
from datetime import datetime

from config import OUTBOX_LOG
from app.models import LeadState


def _send(role: str, to: str, message: str) -> None:
    """Simulated sender. Swap the body with WhatsApp (Twilio / Meta Cloud API) later."""
    line = "-" * 70
    print(f"\n  [NOTIFY -> {role.upper()}] to: {to}\n  {line}")
    for ln in message.splitlines():
        print(f"  {ln}")
    print(f"  {line}")
    with open(OUTBOX_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": datetime.now().isoformat(timespec="seconds"),
                            "role": role, "to": to, "message": message}) + "\n")


def _customer_lines(state: LeadState) -> str:
    """Built ONLY from the client-safe payload."""
    cards = (state.recommendations or {}).get("cards", [])
    if not cards:
        return "Your agent will contact you with suitable options."
    return "\n".join(f"{c['position']}. {c['summary']}" for c in cards)


def _internal_lines(state: LeadState) -> str:
    """Full internal details - staff only."""
    if not state.matches:
        return "No matching homes - please discuss options with the customer."
    rows = []
    for m in state.matches:
        p = m.property
        rows.append(f"{m.rank}. {p.number} | {p.apartment} | {p.bedrooms}BHK/{p.bathrooms}BA | "
                    f"{p.location} | Rs.{p.rent:,}/mo | deposit Rs.{p.deposit:,} | {p.furnished} | "
                    f"pets: {'Yes' if p.pet_friendly else 'No'} | negotiable: {'Yes' if p.negotiable else 'No'}")
    return "\n".join(rows)


def send_all(state: LeadState) -> None:
    c, a = state.customer, state.agent

    _send("customer", c.phone,
          f"Hi {c.name}, thanks for your enquiry!\n"
          f"Your request ({state.requirements.summary()}) has been assigned to {a['name']}.\n"
          f"Contact: {a['phone']} | {a['email']}\n"
          f"Office: {a['office']}\n"
          f"Homes we picked for you:\n{_customer_lines(state)}")

    _send("agent", a["phone"],
          f"NEW LEAD for {a['name']}\n"
          f"Customer: {c.name} ({c.phone})\n\n{state.brief}\n\n"
          f"Matching properties (internal):\n{_internal_lines(state)}")

    _send("admin", "owner@example.com",
          f"Assignment confirmed: {c.name} ({c.phone}) -> {a['name']}.\n"
          f"Requirement: {state.requirements.summary()}")