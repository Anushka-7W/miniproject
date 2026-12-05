from typing import Callable

from config import MAX_FOLLOWUP_QUESTIONS, TOP_N_MATCHES
from app import extractor, matching, allocation, notifications, llm
from app.models import LeadState, Customer


class LeadAgent:
    """
    Agentic controller: inspects state -> decides next action -> calls a tool -> repeats.
    LLM = understanding & writing. Tools = real work. Human admin = approval gate.
    """

    def __init__(self, properties, locations, get_input: Callable[[str], str],
                 approve_fn: Callable[[str], bool]):
        self.properties = properties
        self.locations = locations
        self.get_input = get_input
        self.approve_fn = approve_fn

    # ---------- planner ----------
    def decide(self, s: LeadState) -> str:
        if s.requirements.missing():
            if s.questions_asked >= MAX_FOLLOWUP_QUESTIONS:
                return "ESCALATE_TO_HUMAN"
            return "ASK_FOLLOWUP"
        if not s.searched:
            return "SEARCH_PROPERTIES"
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
    def run(self, customer: Customer, first_message: str) -> LeadState:
        s = LeadState(customer=customer)
        print(f"\nCustomer> {first_message}")
        s.requirements.update(extractor.extract_requirements(first_message, self.locations))

        while True:
            action = self.decide(s)
            missing = s.requirements.missing()
            print(f"\n[AGENT] Decision: {action}" + (f"  (missing: {missing})" if missing else ""))

            if action == "ASK_FOLLOWUP":
                q = extractor.next_question(missing, s.requirements.summary())
                s.questions_asked += 1
                reply = self.get_input(f"Assistant> {q}\nCustomer> ")
                s.requirements.update(extractor.extract_requirements(reply, self.locations))

            elif action == "SEARCH_PROPERTIES":
                print(f"  Requirements captured: {s.requirements.summary()}")
                s.matches = matching.find_matches(self.properties, s.requirements, top_n=TOP_N_MATCHES)
                s.searched = True
                self._print_matches(s)

            elif action == "SELECT_AGENT":
                agents = allocation.load_agents()
                print("  Current agent workload:\n" + allocation.workload_table(agents))
                s.agent = allocation.pick_agent(agents)
                print(f"  Proposed assignment -> {s.agent['name']} "
                      f"(lowest workload: {s.agent['active_leads']} active leads)")

            elif action == "GENERATE_BRIEF":
                s.brief = self._make_brief(s)
                print("  Brief generated:\n")
                for ln in s.brief.splitlines():
                    print(f"    {ln}")

            elif action == "REQUEST_ADMIN_APPROVAL":
                question = (f"[HUMAN-IN-THE-LOOP] Admin: approve assigning {s.customer.name} "
                            f"to {s.agent['name']} and send notifications?")
                s.approved = self.approve_fn(question)
                print(f"  Admin decision: {'APPROVED' if s.approved else 'REJECTED'}")
                if s.approved:
                    allocation.commit_assignment(s.agent["id"], {
                        "customer": s.customer.name, "phone": s.customer.phone,
                        "requirements": s.requirements.to_dict(),
                        "matches": [m.property.number for m in s.matches]})

            elif action == "SEND_NOTIFICATIONS":
                notifications.send_all(s)
                s.notified = True

            elif action == "ESCALATE_TO_HUMAN":
                s.escalated = True
                print("  Could not gather enough details. Flagging for manual follow-up by admin.")
                return s

            elif action == "DONE":
                if s.approved is False:
                    print("  Lead left unassigned for admin to handle manually.")
                else:
                    print("  Lead lifecycle step complete. Agent will follow up with the customer.")
                return s

    # ---------- helpers ----------
    def _print_matches(self, s: LeadState) -> None:
        if not s.matches:
            print("  No properties scored high enough. Escalating note to agent.")
            return
        strong = s.matches[0].score >= 80
        print(f"  Found {len(s.matches)} recommendation(s)"
              + ("" if strong else "  [no exact match - showing best alternatives with trade-offs]"))
        for i, m in enumerate(s.matches, 1):
            p = m.property
            print(f"\n   #{i}  {p.number} ({p.apartment})  score {m.score}%")
            print(f"       {p.bedrooms}BHK/{p.bathrooms}BA | {p.location} | Rs.{p.rent:,}/mo | "
                  f"deposit Rs.{p.deposit:,} | {p.furnished} | pets: {'Yes' if p.pet_friendly else 'No'} "
                  f"| negotiable: {'Yes' if p.negotiable else 'No'}")
            if m.reasons:
                print(f"       + {'; '.join(m.reasons)}")
            if m.tradeoffs:
                print(f"       ~ Trade-offs: {'; '.join(m.tradeoffs)}")

    def _make_brief(self, s: LeadState) -> str:
        facts = {
            "customer": {"name": s.customer.name, "phone": s.customer.phone},
            "requirements": s.requirements.to_dict(),
            "top_matches": [{"property": m.property.number, "score": m.score,
                             "rent": m.property.rent, "location": m.property.location,
                             "pros": m.reasons, "tradeoffs": m.tradeoffs} for m in s.matches],
        }
        system = ("You write concise handoff briefs for real estate agents. Use ONLY the facts given. "
                  "Format: 'Customer Snapshot', 'Must-haves', 'Nice-to-haves', 'Recommended Properties "
                  "(with trade-offs)', 'Suggested Talking Points'. Plain text, no markdown symbols, max 15 lines.")
        text = llm.chat_text(system, str(facts))
        if text:
            return text
        r = s.requirements
        lines = [f"Customer Snapshot: {s.customer.name}, looking for {r.summary()}.",
                 "Recommended Properties:"]
        for m in s.matches:
            lines.append(f" - {m.property.number}: {m.score}% match. "
                         f"{'; '.join(m.tradeoffs) if m.tradeoffs else 'No trade-offs'}")
        lines.append("Talking Points: confirm budget flexibility, schedule property visits.")
        return "\n".join(lines)