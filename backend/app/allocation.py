import json
from datetime import datetime
from typing import List, Dict, Any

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


def commit_assignment(agent_id: str, lead_record: Dict[str, Any]) -> None:
    """Called ONLY after admin approval. Persists workload + logs the lead."""
    agents = load_agents()
    counts = {a["id"]: a["active_leads"] for a in agents}
    counts[agent_id] += 1
    RUNTIME_STATE_JSON.write_text(json.dumps(counts, indent=2), encoding="utf-8")
    lead_record = {**lead_record, "assigned_agent": agent_id,
                   "timestamp": datetime.now().isoformat(timespec="seconds")}
    with open(LEADS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(lead_record) + "\n")


def workload_table(agents: List[Dict[str, Any]]) -> str:
    return "\n".join(f"    {a['name']:<26} active leads: {a['active_leads']}" for a in agents)