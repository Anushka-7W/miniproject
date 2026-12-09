"""UI-free pipeline steps shared by the terminal agent and the client API."""
import threading
from typing import Any, Dict, List, Optional

import config
from app import allocation, client_view, comment_analysis, filtering, llm, matching, notifications, recorder, store
from app.models import Criterion, LeadState, Property

_ASSIGN_LOCK = threading.Lock()


def recommendable(properties: List[Property]) -> List[Property]:
    """Only these may be recommended. Others stay visible to admins only."""
    return [p for p in properties if p.availability in config.RECOMMENDABLE_AVAILABILITY]


def analyse_comment(s: LeadState, text: str, catalog: Dict[str, Any]) -> None:
    s.comment_text = text or ""            # stored exactly as submitted
    s.comments_done = True
    if not (text or "").strip():
        s.comment_analysis = None
        s.log("comments_skipped")
        return
    s.comment_analysis = comment_analysis.analyse(text, s.answers, catalog)
    a = s.comment_analysis
    s.llm_log.append({"stage": "comment_extraction", "used_llm": a["source"] == "llm", "model": a["model"],
                      "output": f"{len(a['items'])} items, {len(a['unmapped'])} unmapped, "
                                f"{len(a['contradictions'])} contradictions (validated against the dataset catalog)"})
    s.log("comments_analysed", f"source={a['source']}, needs_admin_review={a['needs_admin_review']}")


def _claims_by_property(exclude_ref: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {}
    for c in store.active_claims(exclude_ref=exclude_ref):
        out.setdefault(c["property_number"], []).append(c)
    return out


def _preference_requirements(s: LeadState) -> List[Dict[str, Any]]:
    reqs = []
    for a in filtering.preference_answers(s.answers):
        label = a.topic if a.label.startswith("Yes, I'd prefer") else f"{a.topic}: {a.label}"
        reqs.append({"label": label, "criteria": [a.criterion], "mode": "soft", "key": a.key})
    return reqs


def search(s: LeadState, pool: List[Property]) -> None:
    predefined = filtering.active_criteria(s.answers)
    s.requirements = filtering.requirements_from(predefined)

    claims = _claims_by_property(exclude_ref=s.session_ref)
    demand = {k: len(v) for k, v in claims.items()}
    capped = {k for k, v in demand.items() if v >= config.PROPERTY_MAX_ACTIVE_CLAIMS}

    base_all = filtering.apply_criteria(pool, predefined)
    base = [p for p in base_all if p.number not in capped] or base_all    # never hide the only fits
    skipped_capped = sorted({p.number for p in base_all} - {p.number for p in base})

    reqs = comment_analysis.requirement_set(s.comment_analysis)
    hard = [r for r in reqs if r["mode"] == "hard"]
    soft = [r for r in reqs if r["mode"] == "soft"] + _preference_requirements(s)
    hard_crit = [c for r in hard for c in r["criteria"]]
    strict = filtering.apply_criteria(base, hard_crit)

    ceiling = next((c.value for c in predefined if c.key == "rent" and c.op == "max"), None)
    flex = (s.comment_analysis or {}).get("budget_flexibility") or {}
    cap = flex.get("stretch_ceiling")
    extra: List[Property] = []
    if ceiling and cap and cap > ceiling:
        relaxed = ([c for c in predefined if not (c.key == "rent" and c.op == "max")]
                   + [Criterion("rent", "max", cap)] + hard_crit)
        open_pool = [p for p in pool if p.number not in capped]
        extra = [p for p in filtering.apply_criteria(open_pool, relaxed) if p.rent > ceiling]
    stretch = {p.number for p in extra}

    candidates = strict + extra
    if candidates:
        status = "ok"
        s.matches = matching.rank_candidates(candidates, predefined, hard, soft, stretch, ceiling,
                                             config.TOP_N_MATCHES, demand)
    elif base:
        status = "partial_matches"
        s.matches = matching.rank_candidates(base, predefined, hard, soft, set(), ceiling,
                                             config.ALTERNATIVES_N, demand)
    else:
        status = "no_matches"
        relax = [{"label": f"{a.topic}: {a.label}", "criteria": [a.criterion]}
                 for a in s.answers if a.mode == "filter" and a.criterion is not None] + hard
        open_pool = [p for p in pool if p.number not in capped] or pool
        s.matches = matching.closest_alternatives(open_pool, relax, config.ALTERNATIVES_N, demand)
    s.candidate_count = len(candidates)

    strict_nums = {p.number for p in strict}
    excluded = [{"property": p.number, "failed": [r["label"] for r in hard
                                                  if not all(filtering.matches(p, c) for c in r["criteria"])]}
                for p in base if p.number not in strict_nums][:40]
    s.search_report = {
        "status": status,
        "pool_size": len(pool),
        "after_menu_selections": len(base_all),
        "preference_answers_used_for_ranking": [r["label"] for r in _preference_requirements(s)],
        "hard_comment_requirements": [r["label"] for r in hard],
        "soft_comment_preferences": [r["label"] for r in soft if r["key"] not in {a.key for a in s.answers}],
        "after_hard_comment_filters": len(strict),
        "stretch_ceiling": cap if extra else None,
        "stretch_properties": sorted(stretch),
        "skipped_at_capacity": skipped_capped,
        "demand_on_recommended": {m.property.number: demand.get(m.property.number, 0) for m in s.matches},
        "excluded_by_comment_filters": excluded,
        "ranking_rule": ("fewest unmet hard requirements, most soft preferences met, in-budget before stretch, "
                         "fewer other active enquiries, lowest rent"),
    }
    s.searched = True
    s.log("search", f"status={status}, matches={len(s.matches)}")


def present(s: LeadState) -> None:
    status = s.search_report.get("status", "no_matches")
    notices = []
    if any(m.stretch for m in s.matches):
        notices.append("Some homes are slightly above the budget you selected.")
    prefs = [f"{a.topic}: {a.label}" for a in s.answers if not a.skipped]
    s.recommendations = client_view.build_recommendations(
        s.matches, prefs, s.registry, s.session_ref, s.candidate_count, status=status,
        notices=notices, comment_notes=comment_analysis.client_notes(s.comment_analysis))
    s.presented = True


def auto_assign(s: LeadState) -> Optional[Dict[str, Any]]:
    """Always tries to assign an agent.
    - Matched: best-fit agent (continuity > listed agent > area), kept within a fair workload band.
    - No match: the available agent with the LIGHTEST workload, so the client can still connect
      with the team. The enquiry keeps outcome 'not_found' for the admin."""
    status = s.search_report.get("status")
    matched = status == "ok" and bool(s.matches)
    if not matched:
        s.log("no_match", f"search status={status}")
    nums = [m.property.number for m in s.matches] if matched else []

    with _ASSIGN_LOCK:
        agents = allocation.load_agents()
        claims = _claims_by_property(exclude_ref=s.session_ref)
        ctx: Dict[str, Any] = {}
        if matched:
            ctx = {
                "property_numbers": nums,
                "responsible": {m.property.number: m.property.agent_id for m in s.matches},
                "claims": {n: [c["agent_id"] for c in v] for n, v in claims.items()},
                "location": s.requirements.location,
            }
        try:
            s.agent = allocation.pick_agent(agents, ctx)
        except RuntimeError as e:
            s.escalated = True
            s.outcome = "pending"
            s.assignment_reason = str(e)
            s.log("assignment_escalated", str(e))
            recorder.save(s)
            return None

        reason = allocation.explain_choice(agents, s.agent, ctx)
        if not matched:
            reason = ("No home matched all requirements, so the available agent with the lightest "
                      "workload was assigned. " + reason)
        s.assignment_reason = reason
        s.approved = True
        s.outcome = "agent_assigned" if matched else "not_found"
        if matched:
            shared = {n: [c for c in claims.get(n, []) if c["agent_id"] != s.agent["id"]] for n in nums}
            s.search_report["shared_properties"] = {n: v for n, v in shared.items() if v}
        recorder.save(s)                                     # assigned_agent_id -> workload
        if nums:
            store.set_claims(s.session_ref, s.agent["id"], nums)
        store.add_history(s.session_ref, "auto", s.agent["id"], None, "system", s.assignment_reason)
        allocation.commit_assignment(s.agent["id"], {
            "session_ref": s.session_ref,
            "customer": s.customer.name,
            "phone": s.customer.phone,
            "preferences": [f"{a.topic}: {a.label}" for a in s.answers],
            "requirements": s.requirements.to_dict(),
            "comment": s.comment_text,
            "matches": nums,
            "no_match": not matched,
        })

    s.log("auto_assigned" if matched else "no_match_assigned", f"{s.agent['id']}: {s.assignment_reason}")
    s.brief = make_brief(s)
    try:
        notifications.send_all(s)
        s.notified = True
    except Exception as e:                                   # never break the client's flow
        s.log("notification_failed", f"{type(e).__name__}: {e}")
    recorder.save(s)
    return s.agent


def client_assignment(session_ref: str) -> Dict[str, Any]:
    """Client-safe result block. Read from the database so admin reassignments show up."""
    result: Dict[str, Any] = {
        "outcome": "in_progress", "matched": None, "message": "", "agent": None, "next_steps": "",
        "office": {"label": config.OFFICE_LABEL, "map_url": config.OFFICE_MAP_URL},
        "poll_after_ms": config.CLIENT_POLL_INTERVAL_MS,
    }
    e = store.get_enquiry(session_ref)
    if not e:
        return result
    data = e["data"]
    outcome = data.get("outcome")
    contact = allocation.public_contact(allocation.get_agent(e["assigned_agent_id"]))

    if contact:
        name = contact["name"]
        if outcome == "not_found":
            result.update(
                outcome="agent_assigned", matched=False, agent=contact,
                message=(f"{client_view.SORRY} Would you like to connect with our team? "
                         f"We've assigned {name} to help you."),
                next_steps=(f"{name} will reach out {config.AGENT_CONTACT_WINDOW} to understand what you need "
                            "and look at similar homes or upcoming listings. You can also call or email them "
                            "directly, or visit our office."),
            )
        else:
            result.update(
                outcome="agent_assigned", matched=True, agent=contact,
                message="Agent assigned - they will contact you soon.",
                next_steps=(f"{name} will reach out {config.AGENT_CONTACT_WINDOW} to talk through your "
                            "shortlist and arrange property visits. You can also call or email them directly, "
                            "or drop by our office."),
            )
        return result

    if outcome in ("not_found", "pending"):
        no_match = outcome == "not_found" or (data.get("search_report") or {}).get("status") != "ok"
        if no_match:
            result.update(
                outcome="pending", matched=False,
                message=(f"{client_view.SORRY} Would you like to connect with our team? "
                         "An agent will be assigned to you shortly."),
                next_steps="We've saved your requirements. You'll see your agent's details here as soon as "
                           "they are assigned, or you can visit our office.",
            )
        else:
            result.update(
                outcome="pending", matched=True,
                message="Thank you! Your shortlist is saved and an agent will be assigned to you shortly.",
                next_steps="You'll see your agent's details here as soon as they are assigned.",
            )
    return result


def make_brief(s: LeadState) -> str:
    """The LLM sees selections, extracted labels and sanitised cards only: no name, phone or internal ids."""
    cards = (s.recommendations or {}).get("cards", [])
    a = s.comment_analysis
    facts: Dict[str, Any] = {
        "selected_preferences": [f"{x.topic}: {x.label}" for x in s.answers if not x.skipped and x.mode == "filter"],
        "ranking_preferences": [f"{x.topic}: {x.label}" for x in s.answers if not x.skipped and x.mode == "preference"],
        "about_the_client": [f"{x.topic}: {x.label}" for x in s.answers if not x.skipped and x.mode == "profile"],
        "no_preference_on": [x.topic for x in s.answers if x.skipped],
        "additional_preferences_from_comment": [{"requirement": i["label"], "strength": i["strength"],
                                                 "status": i["status"]} for i in (a or {}).get("items", [])],
        "budget_flexibility": ((a or {}).get("budget_flexibility") or {}).get("note"),
        "move_in_timeline": ((a or {}).get("move_in_timeline") or {}).get("text"),
        "search_status": s.search_report.get("status"),
        "homes_matching_all_choices": s.candidate_count,
        "recommended_homes": [{"summary": c["summary"], "highlights": c["highlights"],
                               "tradeoffs": c["tradeoffs"], "in_demand": c.get("in_demand", False)}
                              for c in cards],
    }
    system = ("You write concise handoff briefs for real estate agents. Use ONLY the facts given. "
              "Sections: 'Customer Snapshot', 'Stated Preferences', 'Additional Preferences', 'Flexible On', "
              "'Recommended Homes', 'Suggested Talking Points'. Plain text, no markdown symbols, max 18 lines.")
    text = llm.chat_text(system, str(facts))
    s.llm_log.append({"stage": "agent_brief", "used_llm": bool(text),
                      "model": config.GROQ_MODEL if text else None,
                      "output": "handoff brief written from selections, extracted labels and sanitised cards"})
    if not text:
        lines = [f"Customer Snapshot: {s.customer.name}, looking for {s.requirements.summary()}.",
                 f"Homes matching all choices: {s.candidate_count} (search status: {s.search_report.get('status')}).",
                 "Recommended Homes:"]
        lines += [f" - {c['summary']}" + (f" [{'; '.join(c['tradeoffs'])}]" if c["tradeoffs"] else "") for c in cards] or [" - none"]
        if facts["ranking_preferences"]:
            lines.append("Also prefers: " + ", ".join(facts["ranking_preferences"]))
        if facts["about_the_client"]:
            lines.append("About the client: " + ", ".join(facts["about_the_client"]))
        if facts["no_preference_on"]:
            lines.append("Flexible On: " + ", ".join(facts["no_preference_on"]))
        if s.outcome == "not_found":
            lines.append("Talking Points: no exact match - discuss alternatives, upcoming listings and flexibility.")
        else:
            lines.append("Talking Points: confirm budget flexibility, schedule property visits.")
        text = "\n".join(lines)
    if a:
        extra = ["", "Client comment (verbatim): " + a["original_comment"]]
        flagged = [i["label"] + (f" - {i['note']}" if i["note"] else "") for i in a["items"] if i["status"] != "confirmed"]
        if flagged:
            extra.append("Needs confirmation: " + "; ".join(flagged))
        if a["contradictions"]:
            extra.append("Contradictions: " + "; ".join(c["reason"] for c in a["contradictions"]))
        if a["unmapped"]:
            extra.append("Other notes: " + "; ".join(u["text"] for u in a["unmapped"]))
        text += "\n" + "\n".join(extra)
    return text