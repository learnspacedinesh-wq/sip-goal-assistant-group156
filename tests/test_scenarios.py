"""End-to-end conversation tests: the 5 use cases + negative/edge scenarios (Member 4).

The scenarios themselves live in evaluation/scenarios.py so the report's test
table is generated from exactly what is tested here.
"""
import pytest

from evaluation.scenarios import SCENARIOS, run_scenario


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.sid for s in SCENARIOS])
def test_scenario(scenario, tmp_path):
    run = run_scenario(scenario, tmp_path)
    passed, actual = scenario.check(run)
    assert passed, f"{scenario.sid} expected: {scenario.expected}\nactual: {actual}"


def test_no_false_success_claims(tmp_path):
    """Grounding: a reply may only say 'Done' when the service call actually succeeded."""
    for sc in SCENARIOS:
        run = run_scenario(sc, tmp_path / sc.sid)
        for reply in run.replies:
            if reply.text.startswith("Done - the SIP service"):
                assert reply.action in ("tool:create_sip", "tool:modify_sip"), (sc.sid, reply.action)
