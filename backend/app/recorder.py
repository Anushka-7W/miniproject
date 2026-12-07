"""Serialises a LeadState into the enquiry record that the admin dashboard reads."""
from dataclasses import asdict
from typing import Any, Dict, Tuple

from app import filtering, store
from app.models import LeadState


def stage_status(s: LeadState) -> Tuple[str, str]:
    if not s.preferences_done:
        return "preferences", "in_progress"
    if not s.comments_done:
        return "comments", "in_progress"
    if not s.presented:
        return "searching", "in_progress"
    if s.escalated and s.agent is None:
        return "escalated", "unassigned"
    if s.approved is False:
        return "rejected", "unassigned"
    if s.approved and s.notified:
        return "notified", "assigned"
    if s.approved:
        return "approved", "assigned"
    if s.agent and s.brief:
        return "awaiting_approval", "pending_approval"
    return "presented", "recommended"


def serialize(s: LeadState) -> Dict[str, Any]:
    return {
        "session_ref": s.session_ref,
        "created_at": s.created_at,
        "customer": {"name": s.customer.name, "phone": s.customer.phone},
        "answers": [asdict(a) for a in s.answers],
        "requirements": filtering.requirements_from(filtering.active_criteria(s.answers)).to_dict(),
        "comment": {"original": s.comment_text, "analysis": s.comment_analysis},
        "search_report": s.search_report,
        "candidate_count": s.candidate_count,
        "matches": [{"rank": m.rank, "property_number": m.property.number, "highlights": m.highlights,
                     "tradeoffs": m.tradeoffs, "soft_hits": m.soft_hits, "unmet": m.unmet,
                     "stretch": m.stretch, "why": m.why} for m in s.matches],
        "recommendations": s.recommendations,
        "agent": s.agent,
        "assignment_reason": s.assignment_reason,
        "brief": s.brief,
        "approved": s.approved,
        "notified": s.notified,
        "escalated": s.escalated,
        "llm_log": s.llm_log,
        "events": s.events,
    }


def save(s: LeadState) -> None:
    """Never lets a logging problem break the customer's session."""
    try:
        stage, status = stage_status(s)
        store.upsert_enquiry(s.session_ref, s.customer.name, s.customer.phone, status, stage,
                             s.agent["id"] if (s.agent and s.approved) else None,
                             serialize(s), s.created_at)
    except Exception as e:
        print(f"[recorder warning] could not save enquiry ({type(e).__name__}: {e})")