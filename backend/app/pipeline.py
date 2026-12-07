"""UI-free pipeline steps shared by the terminal agent and the client API."""
from typing import Any, Dict, List

import config
from app import allocation, client_view, comment_analysis, filtering, llm, matching
from app.models import Criterion, LeadState, Property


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


def search(s: LeadState, pool: List[Property]) -> None:
    predefined = filtering.active_criteria(s.answers)
    s.requirements = filtering.requirements_from(predefined)
    base = filtering.apply_criteria(pool, predefined)

    reqs = comment_analysis.requirement_set(s.comment_analysis)
    hard = [r for r in reqs if r["mode"] == "hard"]
    soft = [r for r in reqs if r["mode"] == "soft"]
    hard_crit = [c for r in hard for c in r["criteria"]]
    strict = filtering.apply_criteria(base, hard_crit)

    ceiling = next((c.value for c in predefined if c.key == "rent" and c.op == "max"), None)
    flex = (s.comment_analysis or {}).get("budget_flexibility") or {}
    cap = flex.get("stretch_ceiling")
    extra: List[Property] = []
    if ceiling and cap and cap > ceiling:
        relaxed = ([c for c in predefined if not (c.key == "rent" and c.op == "max")]
                   + [Criterion("rent", "max", cap)] + hard_crit)
        extra = [p for p in filtering.apply_criteria(pool, relaxed) if p.rent > ceiling]
    stretch = {p.number for p in extra}

    candidates, status = strict + extra, "ok"
    if not candidates:
        if base and hard:
            candidates, status = base, "partial_matches"      # closest alternatives, with notes
        else:
            status = "no_matches"
    s.candidate_count = len(strict) + len(extra) if status == "ok" else 0
    s.matches = (matching.rank_candidates(candidates, predefined, hard, soft, stretch, ceiling,
                                          config.TOP_N_MATCHES) if candidates else [])

    strict_nums = {p.number for p in strict}
    excluded = [{"property": p.number, "failed": [r["label"] for r in hard
                                                  if not all(filtering.matches(p, c) for c in r["criteria"])]}
                for p in base if p.number not in strict_nums][:40]
    s.search_report = {
        "status": status,
        "pool_size": len(pool),
        "after_menu_selections": len(base),
        "hard_comment_requirements": [r["label"] for r in hard],
        "soft_comment_preferences": [r["label"] for r in soft],
        "after_hard_comment_filters": len(strict),
        "stretch_ceiling": cap if extra else None,
        "stretch_properties": sorted(stretch),
        "excluded_by_comment_filters": excluded,
        "ranking_rule": "fewest unmet hard requirements, most soft preferences met, in-budget before stretch, lowest rent",
    }
    s.searched = True
    s.log("search", f"status={status}, matches={len(s.matches)}")


def present(s: LeadState) -> None:
    status = s.search_report.get("status", "no_matches")
    notices = []
    if status == "partial_matches":
        notices.append("No home matched everything you asked for, so these are the closest options. "
                       "Differences are noted on each card.")
    if any(m.stretch for m in s.matches):
        notices.append("Some homes are slightly above the budget you selected.")
    prefs = [f"{a.topic}: {a.label}" for a in s.answers if not a.skipped]
    s.recommendations = client_view.build_recommendations(
        s.matches, prefs, s.registry, s.session_ref, s.candidate_count, status=status,
        notices=notices, comment_notes=comment_analysis.client_notes(s.comment_analysis))
    s.presented = True


def propose_agent(s: LeadState) -> List[Dict[str, Any]]:
    agents = allocation.load_agents()
    s.agent = allocation.pick_agent(agents)          # raises RuntimeError when nobody is available
    s.assignment_reason = allocation.explain_choice(agents, s.agent)
    return agents


def make_brief(s: LeadState) -> str:
    """The LLM sees selections, extracted labels and sanitised cards only: no name, phone or internal ids."""
    cards = (s.recommendations or {}).get("cards", [])
    a = s.comment_analysis
    facts: Dict[str, Any] = {
        "selected_preferences": [f"{x.topic}: {x.label}" for x in s.answers if not x.skipped],
        "no_preference_on": [x.topic for x in s.answers if x.skipped],
        "additional_preferences_from_comment": [{"requirement": i["label"], "strength": i["strength"],
                                                 "status": i["status"]} for i in (a or {}).get("items", [])],
        "budget_flexibility": ((a or {}).get("budget_flexibility") or {}).get("note"),
        "move_in_timeline": ((a or {}).get("move_in_timeline") or {}).get("text"),
        "search_status": s.search_report.get("status"),
        "homes_matching_all_choices": s.candidate_count,
        "recommended_homes": [{"summary": c["summary"], "highlights": c["highlights"],
                               "tradeoffs": c["tradeoffs"]} for c in cards],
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
        if facts["no_preference_on"]:
            lines.append("Flexible On: " + ", ".join(facts["no_preference_on"]))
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