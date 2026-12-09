"""Template-based response generation (Member 4).

Why templates and not free generation? In a financial assistant every figure
shown to the user must come from the projection engine or a service record.
Templates make that guarantee easy to check: the only numbers in a reply are
the ones passed into these functions.
"""
from __future__ import annotations

from .formatter import format_horizon, inr, inr_short, ordinal

DISCLAIMER = "Sample return rates, for illustration only - returns are market-linked and not guaranteed [KB-03]."

QUESTIONS = {
    "goal_type": ("What are you saving for? For example: retirement, a child's education, a house, "
                  "a car, a vacation, a wedding, an emergency fund or general wealth creation."),
    "horizon_months": "In how many years do you need this money? (e.g. '10 years' or 'by 2035')",
    "monthly_amount": "How much can you invest every month? (minimum ₹500)",
    "target_amount": "What target amount do you have in mind? (e.g. '25 lakh')",
    "sip_day": "On which date of the month should the SIP be debited? (any day from 1 to 28)",
    "investor_id": ("Please share your investor ID so I can check your KYC "
                    "(format INV + 4 digits, e.g. INV1001)."),
}

SLOT_NAMES = {
    "goal_type": "goal", "horizon_months": "horizon", "monthly_amount": "monthly amount",
    "target_amount": "target amount", "risk_profile": "risk profile", "fund_id": "fund",
    "sip_day": "debit date", "investor_id": "investor ID",
}

GREETING = ("Hello! I'm the SIP Goal Planning Assistant. I can help you:\n"
            "  - plan a goal and project your SIP corpus using sample return rates\n"
            "  - set up a new mock SIP after you confirm the details\n"
            "  - change the amount or debit date of an existing SIP\n"
            "Tell me about your goal, e.g. \"I want to save 25 lakh for my daughter's education in 12 years, "
            "I can invest 8000 a month\".")

GREETING_SHORT = ("Tell me what you're saving for, in how many years you need the money, "
                  "and how much you can invest each month.")

HELP = ("Things you can say:\n"
        "  - \"Plan for retirement in 20 years with 15k a month\"\n"
        "  - \"Make it 15 years instead\" / \"change the amount to 10000\"  (corrections)\n"
        "  - \"Set up the SIP\"  /  \"Increase my SIP SIP100045 to 7000\"  /  \"Show my SIPs\"\n"
        "  - Questions like \"Are returns guaranteed?\" or \"How is the corpus calculated?\"\n"
        "  - \"Start over\" to reset, \"bye\" to finish with a summary.")

OUT_OF_SCOPE = ("Sorry, that's outside what I can help with. I only plan SIP goals, set up mock SIPs "
                "and change existing ones - I can't give stock tips, guarantee returns or do other banking tasks.")

NOT_UNDERSTOOD = "Sorry, I didn't quite get that."


def value_text(slot: str, value, goal_label: str | None = None, goal_names: dict | None = None,
               fund_name: str | None = None) -> str:
    if value is None:
        return "-"
    if slot in ("monthly_amount",):
        return f"{inr(value)}/month"
    if slot == "target_amount":
        return inr_short(value)
    if slot == "horizon_months":
        return format_horizon(value)
    if slot == "sip_day":
        return f"{ordinal(value)} of every month"
    if slot == "goal_type":
        if value == "other" and goal_label:
            return goal_label
        return (goal_names or {}).get(value, value)
    if slot == "fund_id":
        return fund_name or value
    if slot == "risk_profile":
        return str(value).capitalize()
    return str(value)


def correction_ack(slot: str, old_text: str, new_text: str) -> str:
    return f"Updated your {SLOT_NAMES.get(slot, slot)} from {old_text} to {new_text}."


def risk_question(suggested: str, horizon_text: str) -> str:
    return (f"Which risk profile suits you - conservative, moderate or aggressive? "
            f"For a goal {horizon_text} away, {'an' if suggested[0] in 'aeiou' else 'a'} {suggested} profile "
            f"is a common choice [KB-05].")


def projection_text(proj: dict, goal_text: str, fund_name: str | None = None) -> str:
    monthly, months = proj["monthly_amount"], proj["horizon_months"]
    invested = proj["scenarios"][0]["invested"]
    lines = [f"Projection for {goal_text}: {inr(monthly)}/month for {format_horizon(months)} "
             f"(total invested {inr(invested)})"]
    if fund_name:
        s = proj["scenarios"][0]
        lines.append(f"  Using the sample rate for {fund_name}: {s['rate']:.1f}% p.a.")
        lines.append(f"  Projected corpus : {inr(s['corpus'])}  ({inr_short(s['corpus'])})")
        lines.append(f"  Estimated gains  : {inr(s['gains'])}")
        lines.append(f"  In today's money : {inr(s['real_corpus'])} (after 6% inflation) [KB-09]")
    else:
        lines.append(f"  {'Scenario':<14}{'Rate':>7}   {'Projected corpus':>18}   {'Today value*':>15}")
        for s in proj["scenarios"]:
            mark = "  <- your profile" if s["label"] == proj.get("headline") and not proj.get("target_amount") else ""
            lines.append(f"  {s['label']:<14}{s['rate']:>6.1f}%   {inr(s['corpus']):>18}   "
                         f"{inr(s['real_corpus']):>15}{mark}")
    target = proj.get("target_amount")
    if target:
        met = [s["label"] for s in proj["scenarios"] if s["meets_target"]]
        if fund_name:
            status = "is reached" if met else "is NOT reached"
            lines.append(f"Target {inr_short(target)} {status} at this rate.")
        elif len(met) == len(proj["scenarios"]):
            lines.append(f"Target {inr_short(target)}: reached in every scenario.")
        elif met:
            lines.append(f"Target {inr_short(target)}: reached only in the {' and '.join(met)} "
                         f"scenario{'s' if len(met) > 1 else ''}.")
        else:
            lines.append(f"Target {inr_short(target)}: not reached in any scenario.")
        ref = proj["headline"]
        ref_rate = next(s["rate"] for s in proj["scenarios"] if s["label"] == ref)
        if not met or ref not in met:
            extra = f"At {ref_rate:.1f}% you would need about {inr(proj['required_monthly'])}/month"
            if proj.get("months_needed"):
                extra += f", or about {format_horizon(proj['months_needed'])} at {inr(monthly)}/month"
            lines.append(extra + ".")
    if not fund_name:
        lines.append("  *Today value = projected corpus in today's money after 6% p.a. inflation [KB-09].")
    lines.append(f"Formula: FV = P x [((1+i)^n - 1)/i] x (1+i) [KB-02]. {DISCLAIMER}")
    return "\n".join(lines)


def fund_options_text(funds: list[dict], rates: dict[str, float], context: str) -> str:
    lines = [f"Funds that fit {context}:"]
    for n, f in enumerate(funds, 1):
        lines.append(f"  {n}. {f['name']} - {f['category'].replace('_', ' ')}, risk {f['risk_level']}/5, "
                     f"min SIP {inr(f['min_sip'])}, sample return {rates[f['fund_id']]:.1f}% p.a.")
    lines.append("Reply with the option number or the fund name.")
    return "\n".join(lines)


def create_confirmation(p: dict, fund_name: str, investor_name: str, goal_text: str, horizon_text: str,
                        first_debit: str, corpus: float, rate: float, target_text: str | None) -> str:
    goal_line = f"{goal_text} in {horizon_text}" + (f" (target {target_text})" if target_text else "")
    return "\n".join([
        "Please review your SIP before I submit it:",
        f"  Investor        : {p['investor_id']} ({investor_name})",
        f"  Fund            : {fund_name} ({p['fund_id']})",
        f"  Monthly amount  : {inr(p['monthly_amount'])}",
        f"  Debit date      : {ordinal(p['sip_day'])} of every month (first debit expected {first_debit})",
        f"  Goal            : {goal_line}",
        f"  Projected corpus: {inr(corpus)} at a sample {rate:.1f}% p.a. (not guaranteed)",
        "Shall I register this SIP? Reply 'yes' to confirm, 'no' to cancel, or tell me what to change.",
    ])


def modify_confirmation(sip: dict, fund_name: str, changes: dict, old_corpus: float, new_corpus: float,
                        rate: float, months_left: int) -> str:
    lines = [f"Please review the change to {sip['sip_id']} ({fund_name}):"]
    if changes.get("monthly_amount") is not None:
        lines.append(f"  Monthly amount : {inr(sip['monthly_amount'])} -> {inr(changes['monthly_amount'])}")
    if changes.get("sip_day") is not None:
        lines.append(f"  Debit date     : {ordinal(sip['sip_day'])} -> {ordinal(changes['sip_day'])} of every month")
    lines.append(f"  Projection for the remaining {format_horizon(months_left)} at {rate:.1f}% p.a.: "
                 f"{inr(old_corpus)} -> {inr(new_corpus)} (sample rate, not guaranteed)")
    lines.append("Shall I submit this change? Reply 'yes' to confirm or 'no' to cancel.")
    return "\n".join(lines)


def sip_line(sip: dict, fund_name: str) -> str:
    return (f"{sip['sip_id']} - {fund_name}, {inr(sip['monthly_amount'])}/month on the "
            f"{ordinal(sip['sip_day'])}, status {sip['status']}")


def created_text(rec: dict, fund_name: str) -> str:
    return "\n".join([
        "Done - the SIP service has registered your SIP. Here is the confirmation it returned:",
        f"  SIP ID      : {rec['sip_id']}",
        f"  Status      : {rec['status']}",
        f"  Fund        : {fund_name}",
        f"  Amount      : {inr(rec['monthly_amount'])} on the {ordinal(rec['sip_day'])} of every month",
        f"  First debit : {rec['start_date']}",
        f"You can check it any time with \"show {rec['sip_id']}\", or say e.g. \"make it 10000\" to change it.",
    ])


def modified_text(rec: dict, fund_name: str) -> str:
    last = rec["history"][-1] if rec.get("history") else {}
    changed = []
    if "monthly_amount" in last:
        changed.append(f"amount {inr(last['monthly_amount'][0])} -> {inr(last['monthly_amount'][1])}")
    if "sip_day" in last:
        changed.append(f"debit date {ordinal(last['sip_day'][0])} -> {ordinal(last['sip_day'][1])}")
    return (f"Done - the SIP service updated {rec['sip_id']} ({fund_name}): {', '.join(changed)}.\n"
            f"Current record: {inr(rec['monthly_amount'])}/month on the {ordinal(rec['sip_day'])}, "
            f"status {rec['status']}.")
