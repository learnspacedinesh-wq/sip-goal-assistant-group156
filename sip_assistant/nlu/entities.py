"""Rule-based slot / entity extraction (Member 1).

Design: extraction runs in a fixed order and *masks* each matched span, so a
number is never claimed twice (e.g. "2036" in "by 2036" is a horizon, not an
amount; "5th" is a debit date, not ₹5).

    IDs -> horizon -> SIP debit day -> fund choice -> fund names -> amounts
        -> goal / risk keywords -> leftover bare numbers

Leftover numbers without a unit ("make it 15") are returned as `bare_numbers`
so the dialogue manager can resolve them using conversation context.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

MULTIPLIERS = {"hundred": 100, "thousand": 1_000, "lakh": 100_000,
               "million": 1_000_000, "crore": 10_000_000}
ORDINAL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}

GOAL_KEYWORDS: list[tuple[str, str]] = [
    # order matters: more specific phrases first
    (r"\bemergency\b", "emergency_fund"),
    (r"\b(wedding|marriage)\b", "wedding"),
    (r"\b(retire\w*|pension|old age)\b", "retirement"),
    (r"\b(education|college|school|university|studies|degree|tuition)\b", "child_education"),
    (r"\b(house|home|flat|apartment|down ?payment|property)\b", "house"),
    (r"\b(car|vehicle|bike)\b", "car"),
    (r"\b(vacation|trip|travel|holiday|tour)\b", "vacation"),
    (r"\b(wealth|grow my money|financial freedom|long term growth)\b", "wealth_creation"),
]
RISK_KEYWORDS: list[tuple[str, str]] = [
    (r"\b(conservative|low risk|low-risk|safe|cautious|risk averse)\b", "conservative"),
    (r"\b(moderate|medium risk|balanced risk|balanced profile|medium)\b", "moderate"),
    (r"\b(aggressive|high risk|high-risk|risky)\b", "aggressive"),
]
CORRECTION_MARKERS = re.compile(
    r"\b(instead|actually|change|changed|make it|rather|update|switch|correction|"
    r"sorry|oops|i meant|modify|increase|decrease|reduce|raise|lower|not \w+ but|no,)\b|^no\b"
)
MONTHLY_AFTER = re.compile(r"^\s*(?:rs\s*)?(per month|a month|every month|each month|monthly|/ ?month|pm\b|p\.m\.|/mo\b|per mon)")
MONTHLY_BEFORE = re.compile(r"(monthly|invest\w*|put\w*|contribut\w*|sip of|sip amount|afford|spare|deposit\w*|instalment|installment)\s*(?:of\s*|about\s*|around\s*|only\s*)?(?:rs\s*)?$")
TARGET_BEFORE = re.compile(r"(target\w*|corpus|goal of|need\w*|accumulate|reach|build|worth|total|aim\w*|require\w*|get|have)\s*(?:of\s*|about\s*|around\s*|at least\s*|roughly\s*)?(?:rs\s*)?$")


@dataclass
class ExtractionContext:
    """What the dialogue manager is currently waiting for (helps disambiguation)."""
    awaiting: str | None = None
    today: date = field(default_factory=date.today)


@dataclass
class Entities:
    slots: dict = field(default_factory=dict)
    fund_matches: list[str] = field(default_factory=list)
    fund_alias: str | None = None
    choice: int | None = None
    bare_numbers: list[float] = field(default_factory=list)
    is_correction: bool = False
    amount_roles: list[tuple[float, str]] = field(default_factory=list)

    @property
    def has_values(self) -> bool:
        return bool(self.slots or self.fund_matches or self.choice is not None or self.bare_numbers)


class EntityExtractor:
    def __init__(self, fund_aliases: dict[str, list[str]] | None = None):
        # alias -> list of fund ids, longest alias first so "nifty 50 index" beats "index"
        self.fund_aliases = dict(sorted((fund_aliases or {}).items(), key=lambda kv: -len(kv[0])))

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _mask(text: str, start: int, end: int) -> str:
        return text[:start] + " " * (end - start) + text[end:]

    # ------------------------------------------------------------------ main
    def extract(self, norm: str, ctx: ExtractionContext | None = None) -> Entities:
        ctx = ctx or ExtractionContext()
        ent = Entities()
        text = norm
        ent.is_correction = bool(CORRECTION_MARKERS.search(norm))

        # 0. percentages are never slots here (we only use sample rates) -> mask
        for m in re.finditer(r"\d+(?:\.\d+)?\s*(?:%|percent|per cent)", text):
            text = self._mask(text, m.start(), m.end())

        # 1. identifiers -------------------------------------------------------
        for m in re.finditer(r"\binv\s*-?\s*(\d{4})\b", text):
            ent.slots["investor_id"] = f"INV{m.group(1)}"
            text = self._mask(text, m.start(), m.end())
        for m in re.finditer(r"\bsip\s*-?\s*(\d{6})\b", text):
            ent.slots["sip_id"] = f"SIP{m.group(1)}"
            text = self._mask(text, m.start(), m.end())
        # a bare id when we have just asked for one ("1001" -> INV1001)
        if ctx.awaiting in ("investor_id", "modify_id", "view_id"):
            m = re.fullmatch(r"\s*(?:my id is\s*|it'?s\s*)?(\d{4}|\d{6})\s*", text)
            if m:
                key = "investor_id" if len(m.group(1)) == 4 else "sip_id"
                ent.slots[key] = ("INV" if key == "investor_id" else "SIP") + m.group(1)
                text = ""

        # 2. horizon -----------------------------------------------------------
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(years?|months?)\b(?!\s*old)", text):
            value = float(m.group(1))
            months = round(value * 12) if m.group(2).startswith("year") else round(value)
            ent.slots["horizon_months"] = months
            text = self._mask(text, m.start(), m.end())
        for m in re.finditer(r"\b(by|in|till|until|before|around)\s+(?:the year\s+)?(20\d\d)\b", text):
            ent.slots["horizon_months"] = (int(m.group(2)) - ctx.today.year) * 12
            text = self._mask(text, m.start(), m.end())

        # 3. fund choice from a numbered list ("option 2", "the second one") ----
        choosing = ctx.awaiting in ("fund_choice", "sip_choice")
        m = re.search(r"\b(?:option|choice|number|no\.?|#)\s*(\d)\b", text)
        if m:
            ent.choice = int(m.group(1))
            text = self._mask(text, m.start(), m.end())
        else:
            m = re.search(r"\b(first|second|third|fourth|fifth|last)\b(\s+(one|option|fund|sip))?", text)
            if m and (choosing or m.group(2)):
                ent.choice = ORDINAL_WORDS[m.group(1)]
                text = self._mask(text, m.start(), m.end())
            elif choosing:
                m = re.search(r"\b(\d)(?:st|nd|rd|th)\b", text)
                if m:
                    ent.choice = int(m.group(1))
                    text = self._mask(text, m.start(), m.end())

        # 4. SIP debit day ------------------------------------------------------
        m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)\b", text)
        if m:
            ent.slots["sip_day"] = int(m.group(1))
            text = self._mask(text, m.start(), m.end())
        else:
            m = re.search(r"\b(?:date|day|debit(?:ed)?(?:\s+on)?|on the|on)\s+(\d{1,2})\b(?!\s*(?:thousand|lakh|crore|hundred|million|\.\d))", text)
            if m:
                ent.slots["sip_day"] = int(m.group(1))
                text = self._mask(text, m.start(), m.end())

        # 5. fund names / aliases --------------------------------------------
        for alias, fund_ids in self.fund_aliases.items():
            m = re.search(rf"\b{re.escape(alias)}\b", text)
            if m:
                ent.fund_matches = list(fund_ids)
                ent.fund_alias = alias
                text = self._mask(text, m.start(), m.end())
                break

        # 6. money amounts --------------------------------------------------------
        amount_re = re.compile(
            r"(?<![a-z0-9.])(rs\s*)?(\d+(?:\.\d+)?)\s*(hundred|thousand|lakh|crore|million)?(?![\d])")
        for m in amount_re.finditer(text):
            prefix, number, mult = m.group(1), float(m.group(2)), m.group(3)
            value = number * MULTIPLIERS.get(mult, 1)
            after = text[m.end():m.end() + 20]
            before = text[max(0, m.start() - 30):m.start()]
            monthly_marker = bool(MONTHLY_AFTER.search(after)) or bool(MONTHLY_BEFORE.search(before))
            if not (prefix or mult or monthly_marker or value >= 100):
                continue  # small unit-less number -> left for bare-number handling
            role = self._amount_role(value, after, before, ctx)
            ent.amount_roles.append((value, role))
            ent.slots[role] = int(round(value))
            text = self._mask(text, m.start(), m.end())

        # 7. goal and risk keywords ---------------------------------------------
        for pattern, goal in GOAL_KEYWORDS:
            if re.search(pattern, norm):
                ent.slots["goal_type"] = goal
                break
        else:
            if re.search(r"\b(daughter|son|child|children|kids?)\b", norm):
                ent.slots["goal_type"] = "child_education"
        for pattern, risk in RISK_KEYWORDS:
            if re.search(pattern, norm):
                ent.slots["risk_profile"] = risk
                break

        # 8. leftover numbers (no unit) -----------------------------------------
        for m in re.finditer(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)(?![\d])", text):
            ent.bare_numbers.append(float(m.group(1)))
        return ent

    @staticmethod
    def _amount_role(value: float, after: str, before: str, ctx: ExtractionContext) -> str:
        """Decide whether an amount is the monthly SIP or the target corpus."""
        if MONTHLY_AFTER.search(after):
            return "monthly_amount"
        if TARGET_BEFORE.search(before):
            return "target_amount"
        if MONTHLY_BEFORE.search(before):
            return "monthly_amount"
        if ctx.awaiting in ("monthly_amount", "target_amount"):
            return ctx.awaiting
        # Size heuristic: SIPs are rarely >= 1 lakh a month, targets rarely below.
        return "monthly_amount" if value < 100_000 else "target_amount"
