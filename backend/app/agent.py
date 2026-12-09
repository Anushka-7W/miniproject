from typing import Callable, Optional

import config
from app import allocation, comment_analysis, pipeline, recorder
from app.intake import PreferenceInterview
from app.models import Customer, LeadState
from app.terminal_ui import BaseTerminal, MenuItem


def _validate_comment(text: str):
    return True if len(text) <= config.MAX_COMMENT_CHARS else f"Please keep it under {config.MAX_COMMENT_CHARS} characters."


class LeadAgent:
    """
    Agentic controller: inspects state -> decides next action -> runs it -> repeats.
    Customer phase: adaptive interview (at least config.MIN_QUESTIONS questions) -> optional comments
    -> deterministic search -> sanitised cards -> AUTOMATIC agent assignment -> one clear result.
    If nothing matches, the client is offered 'connect with our team' (least-loaded agent).
    There is no approval step; admins can reassign from the dashboard.
    """

    def __init__(self, pool, catalog, ui: BaseTerminal,
                 approve_fn: Optional[Callable[[str], bool]] = None, debug: bool = False):
        self.pool = pool
        self.catalog = catalog
        self.ui = ui
        self.approve_fn = approve_fn      # kept so main.py keeps working; no longer used
        self.debug = debug
        self.interview = PreferenceInterview(ui, pool, debug=debug)
        self._staff_banner_shown = False

    def decide(self, s: LeadState) -> str:
        if not s.preferences_done:
            return "COLLECT_PREFERENCES"
        if not s.comments_done:
            return "COLLECT_COMMENTS"
        if not s.searched:
            return "SEARCH_PROPERTIES"
        if not s.presented:
            return "PRESENT_RECOMMENDATIONS"
        if not s.outcome:
            return "ASSIGN_AGENT"
        return "DONE"

    def run(self, customer: Customer) -> LeadState:
        s = LeadState(customer=customer)
        s.log("session_started", "terminal")
        self._staff_banner_shown = False
        self.interview.on_change = lambda: recorder.save(s)
        recorder.save(s)

        while True:
            action = self.decide(s)
            self._trace(f"decision: {action}")

            if action == "COLLECT_PREFERENCES":
                self.ui.heading("Let's find your home")
                s.answers = self.interview.run(s.answers)
                s.preferences_done = True

            elif action == "COLLECT_COMMENTS":
                self.ui.heading("Anything else we should know?")
                self.ui.say("Your menu choices are saved. If something wasn't covered (for example parking, "
                            "distance to the metro, move-in date), you can tell us in your own words.")
                text = self.ui.ask_text("Additional comments (optional - press Enter to skip)",
                                        validate=_validate_comment)
                pipeline.analyse_comment(s, text, self.catalog)
                if s.comment_analysis:
                    notes = comment_analysis.client_notes(s.comment_analysis)
                    if notes["applied"]:
                        self.ui.say("We noted: " + "; ".join(notes["applied"]))
                    if notes["to_confirm"]:
                        self.ui.say("Your agent will confirm: " + "; ".join(notes["to_confirm"]))

            elif action == "SEARCH_PROPERTIES":
                pipeline.search(s, self.pool)

            elif action == "PRESENT_RECOMMENDATIONS":
                pipeline.present(s)
                self.ui.show_cards(s.recommendations)
                for n in s.recommendations["notices"]:
                    self.ui.say(f"\n  * {n}")

            elif action == "ASSIGN_AGENT":
                pipeline.auto_assign(s)
                self._show_result(s)
                self._show_staff(s)

            elif action == "DONE":
                recorder.save(s)
                self.ui.say("\nDone.")
                return s

            recorder.save(s)

    def _show_result(self, s: LeadState) -> None:
        res = pipeline.client_assignment(s.session_ref)
        self.ui.heading("Your result")
        self.ui.say(res["message"])
        agent = res.get("agent")
        if agent:
            self.ui.say(f"  Your agent: {agent.get('name', '')}")
            if agent.get("phone"):
                self.ui.say(f"  Phone:      {agent['phone']}")
            if agent.get("email"):
                self.ui.say(f"  Email:      {agent['email']}")
        if res.get("next_steps"):
            self.ui.say(res["next_steps"])
        office = res["office"]
        if office.get("phone"):
            self.ui.say(f"Office phone: {office['phone']}")
        self.ui.say(f"{office['label']}: {office['map_url']}")

        if res.get("can_connect"):
            pick = self.ui.choose(res["connect_prompt"], [
                MenuItem("Yes, connect me with the team", True, "option"),
                MenuItem("No, thanks", False, "skip"),
            ])
            if pick is True:
                pipeline.connect_with_team(s)
                self._show_result(s)

    def _show_staff(self, s: LeadState) -> None:
        self._staff_banner()
        if s.agent:
            self.ui.say(f"Assigned -> {s.agent['name']}")
            self.ui.say(f"  Reason: {s.assignment_reason}")
            self.ui.say("Current agent workload:\n" + allocation.workload_table(allocation.load_agents()))
            for num, others in (s.search_report.get("shared_properties") or {}).items():
                ids = ", ".join(sorted({o["agent_id"] for o in others}))
                self.ui.say(f"  Note: property {num} is also being handled by agent(s) {ids}")
        else:
            self.ui.say(f"No agent assigned (outcome: {s.outcome}). {s.assignment_reason}")
        if s.brief:
            self.ui.say("\nBrief:\n")
            for ln in s.brief.splitlines():
                self.ui.say(f"  {ln}")

    def _trace(self, message: str) -> None:
        if self.debug:
            self.ui.say(f"  [debug] {message}")

    def _staff_banner(self) -> None:
        if not self._staff_banner_shown:
            self.ui.heading("STAFF CONSOLE (internal - not shown to customers)")
            self._staff_banner_shown = True