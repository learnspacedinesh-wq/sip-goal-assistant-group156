"""SIP projection engine (Member 3).

Pure functions, no I/O, so they are easy to unit-test against hand-worked
examples.

Future value of a SIP paid at the *start* of every month (annuity-due), the
convention used by most Indian mutual-fund SIP calculators:

    FV = P * [((1 + i)^n - 1) / i] * (1 + i)
    P  = monthly instalment, i = annual_rate / 12 / 100, n = months

Required instalment for a target corpus is the same formula solved for P.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field


def sip_future_value(monthly: float, annual_rate_pct: float, months: int) -> float:
    i = annual_rate_pct / 12 / 100
    if i == 0:
        return monthly * months
    return monthly * (((1 + i) ** months - 1) / i) * (1 + i)


def required_monthly(target: float, annual_rate_pct: float, months: int) -> float:
    unit = sip_future_value(1.0, annual_rate_pct, months)
    return target / unit


def months_to_reach(monthly: float, target: float, annual_rate_pct: float, cap_months: int = 600) -> int | None:
    """Smallest n with FV(n) >= target, or None if not reached within cap."""
    i = annual_rate_pct / 12 / 100
    if i == 0:
        n = math.ceil(target / monthly)
        return n if n <= cap_months else None
    # closed form: (1+i)^n = target*i/(P*(1+i)) + 1
    n = math.log(target * i / (monthly * (1 + i)) + 1) / math.log(1 + i)
    n = math.ceil(n - 1e-9)
    return n if n <= cap_months else None


def real_value(amount: float, inflation_pct: float, months: int) -> float:
    """Value of a future amount in today's money."""
    return amount / ((1 + inflation_pct / 100) ** (months / 12))


@dataclass
class ScenarioResult:
    label: str
    rate: float
    invested: float
    corpus: float
    gains: float
    real_corpus: float
    meets_target: bool | None = None


@dataclass
class Projection:
    monthly_amount: float
    horizon_months: int
    target_amount: float | None
    scenarios: list[ScenarioResult] = field(default_factory=list)
    headline: str | None = None          # label of the scenario to highlight
    required_monthly: float | None = None  # at the headline rate, if target set
    months_needed: int | None = None       # at the headline rate, if target set

    def to_dict(self) -> dict:
        return asdict(self)


def project(monthly: float, months: int, rates: dict[str, float], target: float | None = None,
            headline: str | None = None, inflation_pct: float = 6.0) -> Projection:
    """Project the corpus for every (label -> annual rate) scenario."""
    proj = Projection(monthly, months, target, headline=headline)
    for label, rate in rates.items():
        corpus = sip_future_value(monthly, rate, months)
        invested = monthly * months
        proj.scenarios.append(ScenarioResult(
            label=label, rate=rate, invested=round(invested, 2), corpus=round(corpus, 2),
            gains=round(corpus - invested, 2), real_corpus=round(real_value(corpus, inflation_pct, months), 2),
            meets_target=(corpus >= target) if target else None,
        ))
    if target:
        ref_label = headline if headline in rates else list(rates)[len(rates) // 2]
        ref_rate = rates[ref_label]
        proj.required_monthly = round(required_monthly(target, ref_rate, months), 2)
        proj.months_needed = months_to_reach(monthly, target, ref_rate)
        if proj.headline is None:
            proj.headline = ref_label
    return proj
