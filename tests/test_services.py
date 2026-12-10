"""Unit tests for the mock back-end services (Member 3)."""
from datetime import date

import pytest

from sip_assistant.services import (FundCatalogService, InvestorService, NotFoundError, ServiceError,
                                    ServiceUnavailableError, SIPService)


@pytest.fixture
def sips(tmp_path):
    svc = SIPService(store_path=tmp_path / "store.json", failure_mode="none")
    svc.reset()
    return svc


def test_create_persists_and_audits(sips):
    rec = sips.create_sip("INV1001", "F08", 5000, 5, "retirement", 240)
    assert rec["sip_id"] == "SIP100047" and rec["status"] == "ACTIVE"
    assert sips.get_sip("SIP100047")["monthly_amount"] == 5000
    assert "create_sip" in sips.audit_path.read_text(encoding="utf-8")


def test_modify_records_history(sips):
    rec = sips.modify_sip("SIP100045", monthly_amount=7000)
    assert rec["monthly_amount"] == 7000 and rec["history"][-1]["monthly_amount"] == [5000, 7000]


def test_service_revalidates_inputs(sips):
    with pytest.raises(ServiceError):
        sips.create_sip("INV1001", "F08", 100, 5, "retirement", 240)
    with pytest.raises(ServiceError):
        sips.modify_sip("SIP100045", sip_day=31)


def test_unknown_sip(sips):
    with pytest.raises(NotFoundError):
        sips.get_sip("SIP999999")


def test_failure_injection_once(tmp_path):
    svc = SIPService(store_path=tmp_path / "s.json", failure_mode="once")
    svc.reset()
    with pytest.raises(ServiceUnavailableError):
        svc.create_sip("INV1001", "F08", 5000, 5, "retirement", 240)
    assert len(svc.list_for_investor("INV1001")) == 0          # nothing written on failure
    assert svc.create_sip("INV1001", "F08", 5000, 5, "retirement", 240)["sip_id"] == "SIP100047"


def test_first_debit_date_respects_processing_time(sips):
    assert sips.first_debit_date(5, date(2026, 12, 9)) == date(2027, 1, 5)
    assert sips.first_debit_date(20, date(2026, 12, 9)) == date(2026, 12, 20)
    assert sips.first_debit_date(15, date(2026, 12, 9)) == date(2027, 1, 15)   # 16th is the earliest


def test_fund_suitability_rules():
    cat = FundCatalogService()
    assert cat.check_suitability("F02", 120, 5000, "moderate") == []
    assert any("at least 5 years" in i for i in cat.check_suitability("F02", 36, 5000, "moderate"))
    assert any("not accepting" in i for i in cat.check_suitability("F07", 120, 5000, "aggressive"))
    assert any("minimum SIP" in i for i in cat.check_suitability("F03", 120, 800, None))
    assert any("above a conservative" in i for i in cat.check_suitability("F01", 120, 5000, "conservative"))


def test_suggest_excludes_unsuitable():
    ids = [f["fund_id"] for f in FundCatalogService().suggest("aggressive", 24, 5000)]
    assert ids and all(i in ("F05", "F06") for i in ids)


def test_investor_lookup_and_kyc():
    inv = InvestorService()
    assert inv.can_register_sip(inv.lookup("inv1001"))[0]
    assert not inv.can_register_sip(inv.lookup("INV1003"))[0]
    with pytest.raises(NotFoundError):
        inv.lookup("INV1099")
