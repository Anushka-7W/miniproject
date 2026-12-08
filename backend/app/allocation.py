"""Agent workloads and automatic assignment.

Workload = the agent's baseline `active_leads` from agents.json + enquiries currently
assigned to them in the database. Reassigning or closing an enquiry therefore updates
workloads automatically, with no separate counter to drift.
"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import config
from config import AGENTS_JSON, LEADS_LOG
from app import store


def _base_agents() -> List[Dict[str, Any]]:
    return json.loads(AGENTS_JSON.read_text(encoding="utf-8"))


def load_agents() -> List[Dict[str, Any]]:
    agents = _base_agents()
    live = store.assigned_counts()
    for a in agents:
        base = int(a.get("active_leads", 0) or 0)
        a["base_leads"] = base
        a["live_leads"] = live.get(a["id"], 0)
        a["active_leads"] = base + a["live_leads"]
    return agents


def get_agent(agent_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not agent_id:
        return None
    return next((a for a in load_agents() if a["id"] == agent_id), None)


def public_contact(agent: Optional[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """The ONLY agent fields a client may see."""
    if not agent:
        return None
    raw_contact = agent.get("contact")
    contact = raw_contact if isinstance(raw_contact, dict) else {}
    phone = agent.get("phone") or agent.get("mobile") or contact.get("phone") or \
        (raw_contact if isinstance(raw_contact, str) else None)
    email = agent.get("email") or contact.get("email")
    out = {"name": str(agent.get("name") or "Your agent")}
    if phone:
        out["phone"] = str(phone)
    if email:
        out["email"] = str(email)
    return out


def _fit(agent: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, int]:
    nums = ctx.get("property_numbers", [])
    claims = ctx.get("claims", {})
    responsible = ctx.get("responsible", {})
    location = (ctx.get("location") or "").lower()
    areas = [str(x).lower() for x in (agent.get("areas") or [])]
    return {
        "continuity": sum(1 for n in nums if agent["id"] in claims.get(n, [])),
        "listed_agent": sum(1 for n in nums if responsible.get(n) == agent["id"]),
        "area": 1 if location and location in areas else 0,
    }


def _score(f: Dict[str, int]) -> int:
    return f["continuity"] * 3 + f["listed_agent"] * 2 + f["area"]


def pick_agent(agents: List[Dict[str, Any]], context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """1. available and under the hard cap
       2. within AGENT_LOAD_TOLERANCE of the lowest workload (keeps the load fair)
       3. best fit: already working these homes for other clients > listed agent > covers the area
       4. lowest workload, then agent id."""
    ctx = context or {}
    available = [a for a in agents if a.get("available", True)]
    if not available:
        raise RuntimeError("No agents available - escalate to admin.")
    under = [a for a in available if a["active_leads"] < config.AGENT_MAX_ACTIVE_LEADS]
    if not under:
        raise RuntimeError("All available agents are at full capacity - escalate to admin.")
    lowest = min(a["active_leads"] for a in under)
    eligible = [a for a in under if a["active_leads"] <= lowest + config.AGENT_LOAD_TOLERANCE]
    return min(eligible, key=lambda a: (-_score(_fit(a, ctx)), a["active_leads"], a["id"]))


def explain_choice(agents: List[Dict[str, Any]], chosen: Dict[str, Any],
                   context: Optional[Dict[str, Any]] = None) -> str:
    ctx = context or {}
    f = _fit(chosen, ctx)
    reasons = []
    if f["continuity"]:
        reasons.append(f"already handling {f['continuity']} of the recommended homes for other clients "
                       "(keeps one agent per property)")
    if f["listed_agent"]:
        reasons.append(f"listed agent for {f['listed_agent']} recommended home(s)")
    if f["area"]:
        reasons.append(f"covers {ctx.get('location')}")
    reasons.append(f"workload {chosen['active_leads']} active lead(s), within {config.AGENT_LOAD_TOLERANCE} "
                   f"of the lowest available")
    loads = ", ".join(f"{a['id']}={a['active_leads']}" for a in agents if a.get("available", True))
    return "Automatic: " + "; ".join(reasons) + f". Workloads at assignment time: {loads}."


def commit_assignment(agent_id: str, lead_record: Dict[str, Any]) -> None:
    """Appends to the staff-only leads log. Workload is derived from the database."""
    record = {**lead_record, "assigned_agent": agent_id,
              "timestamp": datetime.now().isoformat(timespec="seconds")}
    with open(LEADS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, default=str) + "\n")


def adjust_counts(old_id: Optional[str], new_id: Optional[str]) -> None:
    """Kept for backward compatibility. Workloads are now computed from the database."""
    return None


def workload_table(agents: List[Dict[str, Any]]) -> str:
    return "\n".join(f"    {a['name']:<26} active leads: {a['active_leads']} / {config.AGENT_MAX_ACTIVE_LEADS}"
                     + ("" if a.get("available", True) else "  (unavailable)") for a in agents)