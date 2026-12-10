"""Unit tests for the projection engine (Member 3)."""
import pytest

from sip_assistant.engine import months_to_reach, project, real_value, required_monthly, sip_future_value


def simulate(monthly, rate, months):
    """Independent month-by-month simulation (deposit at start of month, then growth)."""
    i, balance = rate / 1200, 0.0
    for _ in range(months):
        balance = (balance + monthly) * (1 + i)
    return balance


def test_hand_worked_example():
    # P=1000, 12% p.a. -> i=1%; FV = 1000 * ((1.01^12 - 1)/0.01) * 1.01 = 12,809.33
    assert sip_future_value(1000, 12.0, 12) == pytest.approx(12809.33, abs=0.01)


@pytest.mark.parametrize("monthly,rate,months", [(500, 7.0, 6), (8000, 10.0, 144), (15000, 12.0, 240),
                                                 (100000, 6.5, 480), (2500, 13.5, 37)])
def test_closed_form_matches_simulation(monthly, rate, months):
    assert sip_future_value(monthly, rate, months) == pytest.approx(simulate(monthly, rate, months), rel=1e-9)


def test_zero_rate_is_simple_sum():
    assert sip_future_value(1000, 0.0, 24) == 24000


def test_required_monthly_is_inverse():
    p = required_monthly(2_500_000, 10.0, 144)
    assert sip_future_value(p, 10.0, 144) == pytest.approx(2_500_000, rel=1e-9)


def test_months_to_reach_is_minimal():
    n = months_to_reach(8000, 2_500_000, 10.0)
    assert sip_future_value(8000, 10.0, n) >= 2_500_000 > sip_future_value(8000, 10.0, n - 1)


def test_real_value_discounts_inflation():
    assert real_value(1_060_000, 6.0, 12) == pytest.approx(1_000_000)


def test_project_gap_analysis():
    proj = project(8000, 144, {"Conservative": 7.0, "Moderate": 10.0, "Aggressive": 12.0}, target=2_500_000)
    met = {s.label: s.meets_target for s in proj.scenarios}
    assert met == {"Conservative": False, "Moderate": False, "Aggressive": True}
    assert proj.headline == "Moderate"
    assert proj.required_monthly == pytest.approx(required_monthly(2_500_000, 10.0, 144), abs=0.01)
