"""Slot validation against the project rules in data/rules.json.

Every value is validated before it is written into the dialogue state, so an
invalid value never reaches the projection engine or the SIP service.
Each validator returns (ok, cleaned_value, error_message).
"""
from __future__ import annotations

from typing import Any

from ..response.formatter import format_horizon, inr


class SlotValidator:
    def __init__(self, rules: dict):
        self.rules = rules

    def validate(self, slot: str, value: Any) -> tuple[bool, Any, str | None]:
        method = getattr(self, f"_v_{slot}", None)
        return method(value) if method else (True, value, None)

    def _v_monthly_amount(self, v):
        lo, hi = self.rules["monthly_amount"]["min"], self.rules["monthly_amount"]["max"]
        v = int(round(v))
        if v < lo:
            return False, v, f"The minimum SIP is {inr(lo)} per month, so {inr(v)} is too low."
        if v > hi:
            return False, v, f"The maximum SIP I can register is {inr(hi)} per month."
        return True, v, None

    def _v_target_amount(self, v):
        lo, hi = self.rules["target_amount"]["min"], self.rules["target_amount"]["max"]
        v = int(round(v))
        if v < lo:
            return False, v, f"A target corpus should be at least {inr(lo)}."
        if v > hi:
            return False, v, f"A target above {inr(hi)} is outside what I can plan for."
        return True, v, None

    def _v_horizon_months(self, v):
        lo, hi = self.rules["horizon_months"]["min"], self.rules["horizon_months"]["max"]
        v = int(v)
        if v <= 0:
            return False, v, "That date is not in the future, so I can't use it as a goal horizon."
        if v < lo:
            return False, v, f"SIP goals need a horizon of at least {format_horizon(lo)}."
        if v > hi:
            return False, v, f"I can plan for at most {format_horizon(hi)}."
        return True, v, None

    def _v_sip_day(self, v):
        lo, hi = self.rules["sip_day"]["min"], self.rules["sip_day"]["max"]
        v = int(v)
        if not lo <= v <= hi:
            return False, v, f"The debit date must be between the {lo}st and the {hi}th of the month (you said {v})."
        return True, v, None

    def _v_goal_type(self, v):
        if v not in self.rules["goal_types"]:
            return False, v, "I didn't recognise that goal."
        return True, v, None

    def _v_risk_profile(self, v):
        if v not in ("conservative", "moderate", "aggressive"):
            return False, v, "Risk profile must be conservative, moderate or aggressive."
        return True, v, None
