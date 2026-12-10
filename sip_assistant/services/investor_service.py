"""Mock investor lookup service (Member 3). Read-only, synthetic data only."""
from __future__ import annotations

import json
from pathlib import Path

from .. import config
from .errors import NotFoundError


class InvestorService:
    def __init__(self, path: Path | None = None):
        path = path or config.DATA_DIR / "investors.json"
        self.investors = {i["investor_id"]: i for i in json.loads(path.read_text(encoding="utf-8"))["investors"]}

    def lookup(self, investor_id: str) -> dict:
        investor_id = investor_id.upper()
        if investor_id not in self.investors:
            raise NotFoundError("INVESTOR_NOT_FOUND", f"No investor record matches {investor_id}.")
        return self.investors[investor_id]

    @staticmethod
    def can_register_sip(investor: dict) -> tuple[bool, str | None]:
        if investor["kyc_status"] != "verified":
            return False, f"KYC is '{investor['kyc_status']}' for {investor['investor_id']}; a verified KYC is required."
        if investor["bank_mandate"] != "active":
            return False, f"No active bank mandate for {investor['investor_id']}."
        return True, None
