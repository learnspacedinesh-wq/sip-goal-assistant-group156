"""Unit tests for dialogue state, dependency invalidation and validation (Member 2)."""
import json

from sip_assistant import config
from sip_assistant.dialogue import DialogueState, SlotValidator

RULES = json.loads((config.DATA_DIR / "rules.json").read_text(encoding="utf-8"))


def test_correction_invalidates_dependents():
    st = DialogueState("t")
    st.set_slot("horizon_months", 120)
    st.projection = {"dummy": 1}
    st.fund_check = {"ok": True}
    st.pending_action = {"type": "create_sip"}
    change = st.set_slot("horizon_months", 180)
    assert change.is_correction
    assert st.projection is None and st.fund_check is None and st.pending_action is None
    assert st.corrections[-1] == {"turn": 0, "slot": "horizon_months", "old": 120, "new": 180}


def test_debit_day_change_only_invalidates_pending_action():
    st = DialogueState("t")
    st.set_slot("sip_day", 5)
    st.projection = {"dummy": 1}
    st.pending_action = {"type": "create_sip"}
    st.set_slot("sip_day", 10)
    assert st.projection == {"dummy": 1} and st.pending_action is None


def test_same_value_is_not_a_correction():
    st = DialogueState("t")
    st.set_slot("monthly_amount", 5000)
    assert not st.set_slot("monthly_amount", 5000).is_correction
    assert st.corrections == []


def test_state_round_trip_json():
    st = DialogueState("t")
    st.set_slot("goal_type", "retirement")
    again = DialogueState.from_dict(json.loads(json.dumps(st.to_dict())))
    assert again.slots["goal_type"] == "retirement"


def test_validator_rules():
    v = SlotValidator(RULES)
    assert not v.validate("monthly_amount", 100)[0]
    assert v.validate("monthly_amount", 500)[0]
    assert not v.validate("sip_day", 31)[0]
    assert not v.validate("horizon_months", 3)[0]
    assert not v.validate("horizon_months", -12)[0]
    assert v.validate("horizon_months", 480)[0]
    assert not v.validate("horizon_months", 481)[0]
