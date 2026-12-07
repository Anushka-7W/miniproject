import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from config import AGENTS_JSON, RUNTIME_STATE_JSON, LEADS_LOG


def load_agents() -> List[Dict[str, Any]]:
    agents = json.loads(AGENTS_JSON.read_text(encoding="utf-8"))
    if RUNTIME_STATE_JSON.exists():
        counts = json.loads(RUNTIME_STATE_JSON.read_text(encoding="utf-8"))
        for a in agents:
            a["active_leads"] = counts.get(a["id"], a["active_leads"])
    return agents


def pick_agent(agents: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Least-loaded available agent; ties broken by agent id."""
    available = [a for a in agents if a.get("available", True)]
    if not available:
        raise RuntimeError("No agents available - escalate to admin.")
    return min(available, key=lambda a: (a["active_leads"], a["id"]))


def explain_choice(agents: List[Dict[str, Any]], chosen: Dict[str, Any]) -> str:
    available = [a for a in agents if a.get("available", True)]
    loads = ", ".join(f"{a['id']}={a['active_leads']}" for a in available)
    return (f"Least-loaded available agent ({chosen['active_leads']} active leads). "
            f"Workloads at assignment time: {loads}. Ties are broken by agent id.")


def _write_counts(counts: Dict[str, int]) -> None:
    RUNTIME_STATE_JSON.write_text(json.dumps(counts, indent=2), encoding="utf-8")


def commit_assignment(agent_id: str, lead_record: Dict[str, Any]) -> None:
    """Called ONLY after approval. Persists workload + logs the lead."""
    agents = load_agents()
    counts = {a["id"]: a["active_leads"] for a in agents}
    counts[agent_id] += 1
    _write_counts(counts)
    lead_record = {**lead_record, "assigned_agent": agent_id,
                   "timestamp": datetime.now().isoformat(timespec="seconds")}
    with open(LEADS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(lead_record) + "\n")


def adjust_counts(old_id: Optional[str], new_id: Optional[str]) -> None:
    """Moves one lead between agents (either side may be None: first assignment / closing)."""
    agents = load_agents()
    counts = {a["id"]: a["active_leads"] for a in agents}
    if old_id in counts:
        counts[old_id] = max(0, counts[old_id] - 1)
    if new_id in counts:
        counts[new_id] += 1
    _write_counts(counts)


def workload_table(agents: List[Dict[str, Any]]) -> str:
    return "\n".join(f"    {a['name']:<26} active leads: {a['active_leads']}" for a in agents)