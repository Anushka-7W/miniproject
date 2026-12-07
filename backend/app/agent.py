from typing import Callable

import config
from app import allocation, comment_analysis, notifications, pipeline, recorder, store
from app.intake import PreferenceInterview
from app.models import Customer, LeadState
from app.terminal_ui import BaseTerminal


def _validate_comment(text: str):
    return True if len(text) <= config.MAX_COMMENT_CHARS else f"Please keep it under {config.MAX_COMMENT_CHARS} characters."


class LeadAgent:
    """
    Agentic controller: inspects state -> decides next action -> runs it -> repeats.
    Customer phase: adaptive menu interview -> optional comments -> deterministic search -> sanitised cards.
    Staff phase: agent allocation -> brief -> admin approval gate -> notifications.
    Every step is recorded for the admin dashboard.
    """

    def __init__(self, pool, catalog, ui: BaseTerminal, approve_fn: Callable[[str], bool],
                 debug: bool = False):
        self.pool = pool                  # only recommendable (available) properties
        self.catalog = catalog
        self.ui = ui
        self.approve_fn = approve_fn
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
        if s.agent is None:
            return "SELECT_AGENT"
        if s.brief is None:
            return "GENERATE_BRIEF"
        if s.approved is None:
            return "REQUEST_ADMIN_APPROVAL"
        if s.approved and not s.notified:
            return "SEND_NOTIFICATIONS"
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

            elif action == "SELECT_AGENT":
                self._staff_banner()
                try:
                    agents = pipeline.propose_agent(s)
                except RuntimeError as e:
                    s.escalated = True
                    self.ui.say(f"  {e}")
                    recorder.save(s)
                    return s
                self.ui.say("Current agent workload:\n" + allocation.workload_table(agents))
                self.ui.say(f"Proposed assignment -> {s.agent['name']} ({s.assignment_reason})")

            elif action == "GENERATE_BRIEF":
                s.brief = pipeline.make_brief(s)
                self.ui.say("\nBrief generated:\n")
                for ln in s.brief.splitlines():
                    self.ui.say(f"  {ln}")

            elif action == "REQUEST_ADMIN_APPROVAL":
                recorder.save(s)         # shows as "awaiting approval" in the dashboard while the admin decides
                question = (f"Admin: approve assigning {s.customer.name} to {s.agent['name']} "
                            f"and send notifications?")
                s.approved = self.approve_fn(question)
                self.ui.say(f"Admin decision: {'APPROVED' if s.approved else 'REJECTED'}")
                s.log("admin_decision", "approved" if s.approved else "rejected")
                if s.approved:
                    allocation.commit_assignment(s.agent["id"], {
                        "customer": s.customer.name,
                        "phone": s.customer.phone,
                        "preferences": [f"{a.topic}: {a.label}" for a in s.answers],
                        "requirements": s.requirements.to_dict(),
                        "comment": s.comment_text,
                        "matches": [m.property.number for m in s.matches]})
                    recorder.save(s)
                    store.add_history(s.session_ref, "auto", s.agent["id"], None,
                                      "terminal-admin", s.assignment_reason)

            elif action == "SEND_NOTIFICATIONS":
                notifications.send_all(s)
                s.notified = True

            elif action == "DONE":
                recorder.save(s)
                if s.approved is False:
                    self.ui.say("Lead left unassigned for admin to handle manually.")
                else:
                    self.ui.say("\nDone. The agent will follow up with the customer.")
                return s

            recorder.save(s)

    def _trace(self, message: str) -> None:
        if self.debug:
            self.ui.say(f"  [debug] {message}")

    def _staff_banner(self) -> None:
        if not self._staff_banner_shown:
            self.ui.heading("STAFF CONSOLE (internal - not shown to customers)")
            self._staff_banner_shown = True