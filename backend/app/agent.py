from typing import Callable, Dict, Any

import config
from app import filtering, matching, allocation, notifications, llm, client_view
from app.intake import PreferenceInterview
from app.models import Customer, LeadState
from app.terminal_ui import BaseTerminal


class LeadAgent:
    """
    Agentic controller: inspects state -> decides next action -> runs it -> repeats.
    Customer phase: adaptive menu interview -> deterministic search -> sanitised cards.
    Staff phase: agent allocation -> brief -> admin approval gate -> notifications.
    """

    def __init__(self, properties, ui: BaseTerminal, approve_fn: Callable[[str], bool],
                 debug: bool = False):
        self.properties = properties
        self.ui = ui
        self.approve_fn = approve_fn
        self.debug = debug
        self.interview = PreferenceInterview(ui, properties, debug=debug)
        self._staff_banner_shown = False

    # ---------- planner ----------
    def decide(self, s: LeadState) -> str:
        if not s.preferences_done:
            return "COLLECT_PREFERENCES"
        if not s.searched:
            return "SEARCH_PROPERTIES"
        if not s.presented:
            return "PRESENT_RECOMMENDATIONS"
        if s.agent is None:
            return "SELECT_AGENT"
        if s.brief is None:
            return "GENERATE_BRIEF"
        if s.approved is None:
            return "REQUEST_ADMIN_APPROVAL"
        if s.approved and not s.notified:
            return "SEND_NOTIFICATIONS"
        return "DONE"

    # ---------- main loop ----------
    def run(self, customer: Customer) -> LeadState:
        s = LeadState(customer=customer)
        self._staff_banner_shown = False

        while True:
            action = self.decide(s)
            self._trace(f"decision: {action}")

            if action == "COLLECT_PREFERENCES":
                self.ui.heading("Let's find your home")
                s.answers = self.interview.run(s.answers)
                s.preferences_done = True

            elif action == "SEARCH_PROPERTIES":
                criteria = filtering.active_criteria(s.answers)
                candidates = filtering.apply_criteria(self.properties, criteria)
                s.candidate_count = len(candidates)
                s.requirements = filtering.requirements_from(criteria)
                s.matches = matching.rank_candidates(candidates, criteria, top_n=config.TOP_N_MATCHES)
                s.searched = True

            elif action == "PRESENT_RECOMMENDATIONS":
                preferences = [f"{a.topic}: {a.label}" for a in s.answers if not a.skipped]
                s.recommendations = client_view.build_recommendations(
                    s.matches, preferences, s.registry, s.session_ref, s.candidate_count)
                self.ui.show_cards(s.recommendations)
                s.presented = True

            elif action == "SELECT_AGENT":
                self._staff_banner()
                agents = allocation.load_agents()
                self.ui.say("Current agent workload:\n" + allocation.workload_table(agents))
                try:
                    s.agent = allocation.pick_agent(agents)
                except RuntimeError as e:
                    s.escalated = True
                    self.ui.say(f"  {e}")
                    return s
                self.ui.say(f"Proposed assignment -> {s.agent['name']} "
                            f"(lowest workload: {s.agent['active_leads']} active leads)")

            elif action == "GENERATE_BRIEF":
                s.brief = self._make_brief(s)
                self.ui.say("\nBrief generated:\n")
                for ln in s.brief.splitlines():
                    self.ui.say(f"  {ln}")

            elif action == "REQUEST_ADMIN_APPROVAL":
                question = (f"Admin: approve assigning {s.customer.name} to {s.agent['name']} "
                            f"and send notifications?")
                s.approved = self.approve_fn(question)
                self.ui.say(f"Admin decision: {'APPROVED' if s.approved else 'REJECTED'}")
                if s.approved:
                    allocation.commit_assignment(s.agent["id"], {
                        "customer": s.customer.name,
                        "phone": s.customer.phone,
                        "preferences": [f"{a.topic}: {a.label}" for a in s.answers],
                        "requirements": s.requirements.to_dict(),
                        "matches": [m.property.number for m in s.matches]})

            elif action == "SEND_NOTIFICATIONS":
                notifications.send_all(s)
                s.notified = True

            elif action == "DONE":
                if s.approved is False:
                    self.ui.say("Lead left unassigned for admin to handle manually.")
                else:
                    self.ui.say("\nDone. The agent will follow up with the customer.")
                return s

    # ---------- helpers ----------
    def _trace(self, message: str) -> None:
        if self.debug:
            self.ui.say(f"  [debug] {message}")

    def _staff_banner(self) -> None:
        if not self._staff_banner_shown:
            self.ui.heading("STAFF CONSOLE (internal - not shown to customers)")
            self._staff_banner_shown = True

    def _make_brief(self, s: LeadState) -> str:
        """The LLM only sees the client's selections and the SANITISED cards.
        No name, phone, property number, apartment, owner data or internal notes."""
        cards = (s.recommendations or {}).get("cards", [])
        facts: Dict[str, Any] = {
            "selected_preferences": [f"{a.topic}: {a.label}" for a in s.answers if not a.skipped],
            "no_preference_on": [a.topic for a in s.answers if a.skipped],
            "homes_matching_all_choices": s.candidate_count,
            "recommended_homes": [{"summary": c["summary"], "highlights": c["highlights"]} for c in cards],
        }
        system = ("You write concise handoff briefs for real estate agents. Use ONLY the facts given. "
                  "Sections: 'Customer Snapshot', 'Stated Preferences', 'Flexible On', 'Recommended Homes', "
                  "'Suggested Talking Points'. Plain text, no markdown symbols, max 15 lines.")
        text = llm.chat_text(system, str(facts))
        if text:
            return text

        lines = [f"Customer Snapshot: {s.customer.name}, looking for {s.requirements.summary()}.",
                 f"Homes matching all choices: {s.candidate_count}.",
                 "Recommended Homes:"]
        lines += [f" - {c['summary']}" for c in cards] or [" - none"]
        if facts["no_preference_on"]:
            lines.append("Flexible On: " + ", ".join(facts["no_preference_on"]))
        lines.append("Talking Points: confirm budget flexibility, schedule property visits.")
        return "\n".join(lines)