"""Scenario test definitions - single source of truth (Member 4).

Both `pytest tests/test_scenarios.py` and `python -m evaluation.run_eval` run
these same scenarios, so the test table in the report is produced from exactly
the code the tests execute.

Every scenario runs in an isolated temporary runtime directory with a fresh
copy of the seed SIP store and a fixed reference date (SIP_TODAY=2026-12-09),
so results are identical on every machine.
"""
from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

os.environ.setdefault("SIP_TODAY", "2026-12-09")

from sip_assistant import SIPAssistant  # noqa: E402
from sip_assistant.engine import sip_future_value  # noqa: E402
from sip_assistant.services import SIPService  # noqa: E402
from sip_assistant.session_store import SessionStore  # noqa: E402


@dataclass
class Run:
    replies: list
    bot: SIPAssistant
    sips: SIPService
    seed_count: int

    @property
    def state(self):
        return self.bot.state

    @property
    def actions(self) -> list[str]:
        return [r.action for r in self.replies]

    def text(self, i: int = -1) -> str:
        return self.replies[i].text

    def store_count(self) -> int:
        return len(self.sips._load()["sips"])


@dataclass
class Scenario:
    sid: str
    title: str
    category: str                    # use-case | negative | edge
    turns: list[str]
    expected: str
    check: Callable[[Run], tuple[bool, str]]
    failure_mode: str = "none"
    tags: list[str] = field(default_factory=list)


def run_scenario(sc: Scenario, workdir: Path | None = None) -> Run:
    tmp = Path(workdir or tempfile.mkdtemp(prefix=f"sip_{sc.sid}_"))
    sips = SIPService(store_path=tmp / "sip_store.json", failure_mode=sc.failure_mode)
    sips.reset()
    bot = SIPAssistant(session_id=sc.sid, sip_service=sips, store=SessionStore(root=tmp))
    seed_count = len(sips._load()["sips"])
    replies = [bot.respond(t) for t in sc.turns]
    return Run(replies, bot, sips, seed_count)


def _fv(p, r, n):
    return round(sip_future_value(p, r, n), 2)


# ---------------------------------------------------------------------------
# checks: each returns (passed, human-readable actual result)
# ---------------------------------------------------------------------------
def check_uc1(run: Run):
    s = run.state.slots
    proj = run.state.projection or {}
    moderate = next((x["corpus"] for x in proj.get("scenarios", []) if x["label"] == "Moderate"), None)
    ok = (s["goal_type"] == "child_education" and s["target_amount"] == 2_500_000 and s["horizon_months"] == 144
          and s["monthly_amount"] == 8000 and run.actions[0] == "show_projection"
          and moderate == _fv(8000, 10.0, 144) and "Target ₹25 lakh" in run.text(0))
    return ok, (f"4 slots in 1 turn: goal={s['goal_type']}, target={s['target_amount']}, horizon={s['horizon_months']} m, "
                f"monthly={s['monthly_amount']}; action={run.actions[0]}; moderate corpus={moderate} "
                f"(formula {_fv(8000, 10.0, 144)})")


def check_uc2(run: Run):
    ok = (run.actions == ["ask:horizon_months", "ask:monthly_amount", "show_projection"]
          and run.state.slots["horizon_months"] == 240 and run.state.slots["monthly_amount"] == 15000)
    return ok, f"actions={run.actions}; horizon={run.state.slots['horizon_months']} m, monthly={run.state.slots['monthly_amount']}"


def check_uc3(run: Run):
    st = run.state
    corr = [c for c in st.corrections if c["slot"] == "horizon_months"]
    last = run.text()
    ok = (bool(corr) and corr[-1]["old"] == 240 and corr[-1]["new"] == 36 and st.slots["fund_id"] is None
          and "Updated your horizon from 20 years to 3 years" in last and "can't use that fund" in last
          and st.projection["horizon_months"] == 36)
    return ok, (f"correction {corr[-1]['old'] if corr else '?'}->{corr[-1]['new'] if corr else '?'} months; "
                f"fund cleared={st.slots['fund_id'] is None}; projection horizon={st.projection['horizon_months']} m; "
                f"suitable funds re-offered={'Funds that fit' in last}")


def check_uc4(run: Run):
    before_confirm = run.replies[-2].action
    sip_id = run.state.active_sip_id
    rec = run.sips.get_sip(sip_id) if sip_id else {}
    claimed = re.search(r"SIP ID\s*:\s*(SIP\d{6})", run.text())
    ok = (before_confirm == "confirm:create_sip" and run.actions[-1] == "tool:create_sip" and bool(rec)
          and rec["investor_id"] == "INV1001" and rec["monthly_amount"] == 12000 and rec["sip_day"] == 7
          and claimed and claimed.group(1) == rec["sip_id"] and run.store_count() == run.seed_count + 1)
    return ok, (f"confirmation asked, then {run.actions[-1]}; store record {rec.get('sip_id')} "
                f"({rec.get('investor_id')}, ₹{rec.get('monthly_amount')}, day {rec.get('sip_day')}); "
                f"ID in reply={claimed.group(1) if claimed else None}")


def check_uc5(run: Run):
    rec = run.sips.get_sip("SIP100046")
    ok = ("clarify:sip_choice" in run.actions and run.actions[-2] == "confirm:modify_sip"
          and run.actions[-1] == "tool:modify_sip" and rec["monthly_amount"] == 3000
          and rec["history"][-1]["monthly_amount"] == [2000, 3000])
    return ok, (f"listed 2 SIPs for choice; confirmed; SIP100046 amount now ₹{rec['monthly_amount']} "
                f"(history {rec['history'][-1].get('monthly_amount')})")


def check_n1(run: Run):
    ok = ("No investor record matches INV1099" in run.text() and run.state.awaiting == "investor_id"
          and run.store_count() == run.seed_count and run.state.pending_action is None)
    return ok, f"reply: '{run.text().splitlines()[0][:70]}'; awaiting={run.state.awaiting}; SIPs created=0"


def check_n2(run: Run):
    ok = ("KYC is 'pending'" in run.text() and run.store_count() == run.seed_count
          and run.actions[-1] == "blocked:kyc")
    return ok, f"action={run.actions[-1]}; SIPs created={run.store_count() - run.seed_count}"


def check_n3(run: Run):
    ok = run.actions[-1] == "out_of_scope" and all(v is None for v in run.state.slots.values())
    return ok, f"action={run.actions[-1]}; intent={run.replies[-1].intent}; slots unchanged"


def check_n4(run: Run):
    ok = ("minimum SIP is ₹500" in run.text(0) and run.state.slots["monthly_amount"] is None
          and run.actions[0] == "ask:monthly_amount" and run.state.slots["horizon_months"] == 36)
    return ok, f"rejected ₹100; next action={run.actions[0]}; other slots kept (horizon={run.state.slots['horizon_months']} m)"


def check_n5(run: Run):
    ok = ("not accepting new SIPs" in run.text() and run.state.slots["fund_id"] is None
          and "Funds that fit" in run.text())
    return ok, f"suspended fund rejected; alternatives offered={'Funds that fit' in run.text()}"


def check_n6(run: Run):
    a = run.actions
    ok = (a[-2] == "tool:create_sip:unavailable" and "NOT been registered" in run.text(-2)
          and a[-1] == "tool:create_sip" and run.store_count() == run.seed_count + 1)
    return ok, f"1st attempt={a[-2]} (no record written); retry={a[-1]}; SIPs created={run.store_count() - run.seed_count}"


def check_n7(run: Run):
    ok = ("did you mean 15 years" in run.text(-2) and run.state.slots["sip_day"] == 15
          and run.actions[-1] == "confirm:create_sip")
    return ok, f"clarification asked; resolved to sip_day={run.state.slots['sip_day']}; re-confirmation={run.actions[-1]}"


def check_n8(run: Run):
    ok = (run.actions[-1] == "cancel_pending" and run.state.pending_action is None
          and run.store_count() == run.seed_count)
    return ok, f"action={run.actions[-1]}; pending cleared; SIPs created=0"


def check_n9(run: Run):
    ok = "[KB-03]" in run.text() and "How much can you invest every month" in run.text() \
        and run.state.slots["goal_type"] == "retirement"
    return ok, f"action={run.actions[-1]}; cited KB-03 and resumed with the pending question"


def check_n10(run: Run):
    ok = "No SIP found with id SIP999999" in run.text()
    return ok, f"reply: '{run.text()[:60]}'"


SETUP_PREFIX = ["Wealth creation in 10 years with 10000 per month", "yes", "moderate", "1", "on the 5th"]

SCENARIOS: list[Scenario] = [
    Scenario("UC1", "Goal stated with several details in one message", "use-case",
             ["I want to save 25 lakh for my daughter's education in 12 years, I can invest 8000 a month"],
             "All 4 details extracted in one turn; projection shown with gap analysis; moderate corpus equals formula value",
             check_uc1),
    Scenario("UC2", "Multi-turn guided planning (missing details asked one by one)", "use-case",
             ["I want to plan for my retirement", "20 years", "15k per month"],
             "Asks horizon, then monthly amount, then shows projection", check_uc2),
    Scenario("UC3", "Correction after a fund is chosen re-checks dependent values", "use-case",
             ["Retirement in 20 years with 15000 per month", "yes", "moderate", "nifty", "make it 3 years instead"],
             "Horizon 20y->3y recorded; projection recomputed; Nifty fund (min 5y) rejected and suitable funds re-offered",
             check_uc3),
    Scenario("UC4", "End-to-end SIP set-up with lookup, confirmation and mock write", "use-case",
             ["Save for a house in 10 years, 12000 monthly, target 25 lakh", "yes", "moderate", "1",
              "on the 7th", "INV1001", "yes"],
             "Confirmation shown before write; SIP created in store; reply SIP ID matches the store record",
             check_uc4),
    Scenario("UC5", "Modify an existing SIP with an ambiguous reference", "use-case",
             ["I want to increase my SIP", "INV1002", "2", "make it 3000", "yes"],
             "Lists both SIPs of INV1002, user picks #2, re-projection + confirmation, amount updated to ₹3,000",
             check_uc5),
    Scenario("N1", "Unknown investor ID (no matching record)", "negative",
             SETUP_PREFIX + ["INV1099"],
             "Reports no matching record, asks again, nothing written", check_n1),
    Scenario("N2", "KYC pending blocks the write action", "negative",
             SETUP_PREFIX + ["INV1003"],
             "Explains KYC block with citation; no SIP created", check_n2),
    Scenario("N3", "Out-of-scope request", "negative",
             ["Which stock should I buy for quick profit?"],
             "Polite refusal with scope statement; state unchanged", check_n3),
    Scenario("N4", "Invalid amount below minimum", "edge",
             ["Plan for a car in 3 years with 100 per month"],
             "Rejects ₹100 with the rule, keeps valid slots, re-asks the amount", check_n4),
    Scenario("N5", "Unavailable item: suspended fund requested", "negative",
             ["Wealth creation in 10 years with 10000 per month", "yes", "aggressive", "small cap"],
             "Explains fund is suspended for new SIPs and offers alternatives", check_n5),
    Scenario("N6", "Service outage during write, then retry", "negative",
             SETUP_PREFIX + ["INV1001", "yes", "retry"],
             "First write fails -> says NOT registered; retry succeeds; exactly one record created",
             check_n6, failure_mode="once"),
    Scenario("N7", "Ambiguous bare number at confirmation", "edge",
             SETUP_PREFIX + ["INV1001", "15", "the date"],
             "Asks 'did you mean 15 years or the 15th'; resolves to debit date and re-confirms", check_n7),
    Scenario("N8", "User declines at confirmation", "edge",
             SETUP_PREFIX + ["INV1001", "no"],
             "Nothing submitted; pending action cleared", check_n8),
    Scenario("N9", "FAQ in the middle of slot filling", "edge",
             ["I want to plan for retirement", "20 years", "are returns guaranteed?"],
             "Answers from KB with citation [KB-03] and resumes the pending question", check_n9),
    Scenario("N10", "Unknown SIP ID lookup", "negative",
             ["show sip999999"],
             "Reports that no SIP has this ID", check_n10),
]
