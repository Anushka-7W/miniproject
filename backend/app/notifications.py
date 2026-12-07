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


def _customer_lines(s: LeadState) -> str:
    cards = (s.recommendations or {}).get("cards", [])
    if not cards:
        return "No close matches yet - your agent will discuss options with you."
    return "\n".join(f"{c['position']}. {c['summary']}" + (f" ({'; '.join(c['tradeoffs'])})" if c["tradeoffs"] else "")
                     for c in cards)


def _agent_lines(s: LeadState) -> str:
    if not s.matches:
        return "No close matches found - please discuss options with the customer."
    rows = []
    for m in s.matches:
        p = m.property
        rows.append(f"{m.rank}. {p.number} | {p.apartment} | {p.bedrooms}BHK/{p.bathrooms}BA | {p.location} | "
                    f"Rs.{p.rent:,}/mo | {p.furnished} | {p.availability}")
    return "\n".join(rows)


def send_all(s: LeadState) -> None:
    c, a = s.customer, s.agent
    _send("customer", c.phone,
          f"Hi {c.name}, thanks for your enquiry!\n"
          f"Your request ({s.requirements.summary()}) has been assigned to {a['name']}.\n"
          f"Contact: {a['phone']} | {a['email']}\nOffice: {a['office']}\n"
          f"Homes for you:\n{_customer_lines(s)}")
    _send("agent", a["phone"],
          f"NEW LEAD for {a['name']}\nCustomer: {c.name} ({c.phone})\n\n{s.brief}\n\n"
          f"Matching properties (internal refs):\n{_agent_lines(s)}")
    _send("admin", "owner@example.com",
          f"Assignment confirmed: {c.name} ({c.phone}) -> {a['name']}.\n"
          f"Requirement: {s.requirements.summary()}")