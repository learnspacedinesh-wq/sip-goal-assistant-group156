"""Unit tests for preprocessing, entity extraction and intent classification (Member 1)."""
import json
from datetime import date

import pytest

from sip_assistant import config
from sip_assistant.nlu import EntityExtractor, ExtractionContext, IntentClassifier, normalise
from sip_assistant.services import FundCatalogService

CATALOG = FundCatalogService()
EXTRACTOR = EntityExtractor(CATALOG.aliases())
CTX = ExtractionContext(today=date(2026, 12, 9))
ENTITY_CASES = json.loads((config.DATA_DIR / "eval" / "entity_test.json").read_text(encoding="utf-8"))["examples"]


@pytest.mark.parametrize("raw,expected", [
    ("₹1,50,000", "rs 150000"),
    ("5k per month", "5 thousand per month"),
    ("25L target", "25 lakh target"),
    ("2cr", "2 crore"),
    ("twenty five years", "25 years"),
    ("a decade", "10 years"),
    ("the second one", "the second one"),      # 'one' as a pronoun is kept
])
def test_normalise(raw, expected):
    assert normalise(raw).norm == expected


def test_spelling_correction():
    assert "retirement" in normalise("planning for retirment").norm


@pytest.mark.parametrize("case", ENTITY_CASES, ids=[c["text"][:40] for c in ENTITY_CASES])
def test_entity_extraction(case):
    ent = EXTRACTOR.extract(normalise(case["text"]).norm, CTX)
    for slot, value in case["expected"].items():
        assert ent.slots.get(slot) == value, f"{slot}: got {ent.slots.get(slot)}"


def test_ambiguous_fund_alias_returns_all_matches():
    ent = EXTRACTOR.extract(normalise("put it in the index fund").norm, CTX)
    assert sorted(ent.fund_matches) == ["F02", "F03"]


def test_bare_number_left_for_context():
    ent = EXTRACTOR.extract(normalise("make it 15").norm, CTX)
    assert ent.bare_numbers == [15.0] and ent.is_correction and not ent.slots


def test_context_turns_bare_id_into_investor_id():
    ent = EXTRACTOR.extract("1001", ExtractionContext(awaiting="investor_id"))
    assert ent.slots == {"investor_id": "INV1001"}


def test_percentages_are_not_slots():
    ent = EXTRACTOR.extract(normalise("can you guarantee 25 percent returns").norm, CTX)
    assert not ent.slots and not ent.bare_numbers


def test_intent_accuracy_on_held_out_set():
    clf = IntentClassifier()
    data = json.loads((config.DATA_DIR / "eval" / "intent_test.json").read_text(encoding="utf-8"))["examples"]
    correct = sum(clf.predict(normalise(t).norm).intent == y for t, y in data)
    assert correct / len(data) >= 0.80   # regression floor; measured value is reported by run_eval


@pytest.mark.parametrize("text,intent", [("yes", "affirm"), ("no", "deny"), ("start over", "restart"),
                                         ("ok bye", "goodbye"), ("hello", "greet")])
def test_rule_intents(text, intent):
    assert IntentClassifier().predict(text).intent == intent
