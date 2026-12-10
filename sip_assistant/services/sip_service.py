"""Mock SIP registration back-end (Member 3).

This is the 'write' service. It persists SIPs to runtime/sip_store.json and
appends every call to runtime/sip_audit.jsonl, so any SIP id the assistant
reports can be verified independently of the chat.

The service re-validates its inputs (it does not trust the dialogue layer),
and can simulate an outage through SIP_MOCK_FAILURE=once|always so that the
assistant's error handling can be demonstrated and tested.
"""
from __future__ import annotations

import json
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

from .. import config
from ..response.formatter import inr
from .errors import NotFoundError, ServiceError, ServiceUnavailableError


class SIPService:
    def __init__(self, store_path: Path | None = None, seed_path: Path | None = None,
                 failure_mode: str | None = None, rules: dict | None = None):
        self.store_path = store_path or config.RUNTIME_DIR / "sip_store.json"
        self.seed_path = seed_path or config.DATA_DIR / "seed_sips.json"
        self.audit_path = self.store_path.with_name("sip_audit.jsonl")
        self.failure_mode = failure_mode if failure_mode is not None else config.mock_failure_mode()
        self._failed_once = False
        self.rules = rules or json.loads((config.DATA_DIR / "rules.json").read_text(encoding="utf-8"))
        if not self.store_path.exists():
            self.reset()

    # -- persistence --------------------------------------------------------------
    def reset(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.seed_path, self.store_path)

    def _load(self) -> dict:
        return json.loads(self.store_path.read_text(encoding="utf-8"))

    def _save(self, data: dict) -> None:
        tmp = self.store_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.store_path)  # atomic on the same file system

    def _audit(self, op: str, payload: dict, outcome: str) -> None:
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "op": op,
                                 "payload": payload, "outcome": outcome}) + "\n")

    def _maybe_fail(self, op: str, payload: dict) -> None:
        if self.failure_mode == "always" or (self.failure_mode == "once" and not self._failed_once):
            self._failed_once = True
            self._audit(op, payload, "SERVICE_UNAVAILABLE")
            raise ServiceUnavailableError("SERVICE_UNAVAILABLE",
                                          "The SIP registration service timed out (simulated outage).")

    # -- validation -------------------------------------------------------------
    def _validate(self, amount: int | None = None, day: int | None = None) -> None:
        r = self.rules
        if amount is not None and not (r["monthly_amount"]["min"] <= amount <= r["monthly_amount"]["max"]):
            raise ServiceError("INVALID_AMOUNT", f"Monthly amount {inr(amount)} is outside the allowed range.")
        if day is not None and not (r["sip_day"]["min"] <= day <= r["sip_day"]["max"]):
            raise ServiceError("INVALID_DAY", f"Debit day {day} must be between 1 and 28.")

    def first_debit_date(self, sip_day: int, today: date | None = None) -> date:
        """Next occurrence of sip_day that is at least the mandate processing time away."""
        today = today or config.today()
        earliest = today + timedelta(days=self.rules["mandate_processing_days"])
        candidate = earliest.replace(day=sip_day) if sip_day >= earliest.day else None
        if candidate is None:
            year, month = (earliest.year + 1, 1) if earliest.month == 12 else (earliest.year, earliest.month + 1)
            candidate = date(year, month, sip_day)
        return candidate

    # -- public API ----------------------------------------------------------------
    def get_sip(self, sip_id: str) -> dict:
        for sip in self._load()["sips"]:
            if sip["sip_id"] == sip_id.upper():
                return sip
        raise NotFoundError("SIP_NOT_FOUND", f"No SIP found with id {sip_id.upper()}.")

    def list_for_investor(self, investor_id: str) -> list[dict]:
        return [s for s in self._load()["sips"] if s["investor_id"] == investor_id.upper()]

    def create_sip(self, investor_id: str, fund_id: str, monthly_amount: int, sip_day: int,
                   goal_type: str, horizon_months: int) -> dict:
        payload = dict(investor_id=investor_id, fund_id=fund_id, monthly_amount=monthly_amount,
                       sip_day=sip_day, goal_type=goal_type, horizon_months=horizon_months)
        self._maybe_fail("create_sip", payload)
        self._validate(monthly_amount, sip_day)
        data = self._load()
        record = {
            "sip_id": f"SIP{data['next_sequence']}",
            **payload,
            "status": "ACTIVE",
            "start_date": self.first_debit_date(sip_day).isoformat(),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "history": [],
        }
        data["next_sequence"] += 1
        data["sips"].append(record)
        self._save(data)
        self._audit("create_sip", payload, record["sip_id"])
        return record

    def modify_sip(self, sip_id: str, monthly_amount: int | None = None, sip_day: int | None = None) -> dict:
        payload = dict(sip_id=sip_id, monthly_amount=monthly_amount, sip_day=sip_day)
        self._maybe_fail("modify_sip", payload)
        self._validate(monthly_amount, sip_day)
        data = self._load()
        for sip in data["sips"]:
            if sip["sip_id"] == sip_id.upper():
                if sip["status"] != "ACTIVE":
                    raise ServiceError("SIP_NOT_ACTIVE", f"{sip_id} is {sip['status']} and cannot be modified.")
                change = {"at": datetime.now().isoformat(timespec="seconds")}
                if monthly_amount is not None:
                    change["monthly_amount"] = [sip["monthly_amount"], monthly_amount]
                    sip["monthly_amount"] = monthly_amount
                if sip_day is not None:
                    change["sip_day"] = [sip["sip_day"], sip_day]
                    sip["sip_day"] = sip_day
                sip["history"].append(change)
                self._save(data)
                self._audit("modify_sip", payload, "OK")
                return sip
        raise NotFoundError("SIP_NOT_FOUND", f"No SIP found with id {sip_id.upper()}.")
