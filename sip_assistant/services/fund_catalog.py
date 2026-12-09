"""Mock fund-catalog lookup service (Member 3).

Read-only. Answers three questions for the dialogue manager:
  * get(fund_id)                       -> fund record or NotFoundError
  * suggest(risk, horizon, amount)     -> ranked funds the user may choose
  * check_suitability(fund, ...)       -> list of rule violations (empty = OK)
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import config
from ..response.formatter import inr
from .errors import NotFoundError


class FundCatalogService:
    def __init__(self, funds_path: Path | None = None, returns_path: Path | None = None):
        funds_path = funds_path or config.DATA_DIR / "funds.json"
        returns_path = returns_path or config.DATA_DIR / "return_assumptions.json"
        self.funds = {f["fund_id"]: f for f in json.loads(funds_path.read_text(encoding="utf-8"))["funds"]}
        self.returns = json.loads(returns_path.read_text(encoding="utf-8"))

    # -- lookups -------------------------------------------------------------
    def get(self, fund_id: str) -> dict:
        if fund_id not in self.funds:
            raise NotFoundError("FUND_NOT_FOUND", f"No fund with id {fund_id} in the catalog.")
        return self.funds[fund_id]

    def aliases(self) -> dict[str, list[str]]:
        """alias text -> fund ids (used by the entity extractor)."""
        table: dict[str, list[str]] = {}
        for f in self.funds.values():
            names = [f["name"].lower(), f["name"].lower().replace("kaveri ", "")] + f["aliases"]
            for alias in names:
                table.setdefault(alias, [])
                if f["fund_id"] not in table[alias]:
                    table[alias].append(f["fund_id"])
        return table

    def sample_rate(self, fund_id: str) -> float:
        return self.returns["categories"][self.get(fund_id)["category"]]

    def profile_rate(self, profile: str) -> float:
        return self.returns["risk_profiles"][profile]["rate"]

    def profile_rates(self) -> dict[str, float]:
        return {p["label"]: p["rate"] for p in self.returns["risk_profiles"].values()}

    # -- rules ---------------------------------------------------------------
    def check_suitability(self, fund_id: str, horizon_months: int | None, monthly_amount: int | None,
                          risk_profile: str | None) -> list[str]:
        f = self.get(fund_id)
        issues = []
        if f["status"] != "open":
            issues.append(f"{f['name']} is not accepting new SIPs right now ({f.get('status_reason', f['status'])}).")
        if monthly_amount is not None and monthly_amount < f["min_sip"]:
            issues.append(f"{f['name']} needs a minimum SIP of {inr(f['min_sip'])} per month.")
        if horizon_months is not None and horizon_months < f["min_horizon_years"] * 12:
            issues.append(f"{f['name']} is meant for horizons of at least {f['min_horizon_years']} years.")
        if risk_profile:
            max_level = self.returns["risk_profiles"][risk_profile]["max_risk_level"]
            if f["risk_level"] > max_level:
                issues.append(f"{f['name']} (risk level {f['risk_level']}/5) is above a {risk_profile} profile "
                              f"(max {max_level}/5).")
        return issues

    def suggest(self, risk_profile: str, horizon_months: int, monthly_amount: int, limit: int = 3) -> list[dict]:
        """Open funds that pass every rule, highest sample return first."""
        ok = [f for f in self.funds.values()
              if not self.check_suitability(f["fund_id"], horizon_months, monthly_amount, risk_profile)]
        ok.sort(key=lambda f: (-self.returns["categories"][f["category"]], f["fund_id"]))
        return ok[:limit]
