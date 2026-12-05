import json
from datetime import datetime
from typing import Dict, Any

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


def _property_lines(state: LeadState) -> str:
    if not state.matches:
        return "No close matches found - please discuss options with the customer."
    rows = []
    for i, m in enumerate(state.matches, 1):
        p = m.property
        rows.append(f"{i}. {p.number} | {p.apartment} | {p.bedrooms}BHK/{p.bathrooms}BA | "
                    f"{p.location} | Rs.{p.rent:,}/mo | {p.furnished} | match {m.score}%")
    return "\n".join(rows)


def send_all(state: LeadState) -> None:
    c, a = state.customer, state.agent

    _send("customer", c.phone,
          f"Hi {c.name}, thanks for your enquiry!\n"
          f"Your request ({state.requirements.summary()}) has been assigned to {a['name']}.\n"
          f"Contact: {a['phone']} | {a['email']}\n"
          f"Office: {a['office']}\n"
          f"Top properties for you:\n{_property_lines(state)}")

    _send("agent", a["phone"],
          f"NEW LEAD for {a['name']}\n"
          f"Customer: {c.name} ({c.phone})\n\n{state.brief}\n\n"
          f"Matching properties:\n{_property_lines(state)}")

    _send("admin", "owner@example.com",
          f"Assignment confirmed: {c.name} ({c.phone}) -> {a['name']}.\n"
          f"Requirement: {state.requirements.summary()}")