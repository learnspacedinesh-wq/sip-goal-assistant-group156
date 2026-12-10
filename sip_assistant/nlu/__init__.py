"""NLU pipeline: preprocessing -> intent -> entities (Member 1)."""
from __future__ import annotations

from dataclasses import dataclass

from .entities import Entities, EntityExtractor, ExtractionContext
from .intent import IntentClassifier, IntentResult
from .preprocess import PreprocessedText, normalise
from .retriever import FAQRetriever, RetrievedArticle

# Slots that come from a keyword alone. A question like "is my money safe?"
# mentions "safe" (-> conservative) but is not the user choosing a risk profile.
WEAK_SLOTS = {"goal_type", "risk_profile"}


@dataclass
class NLUResult:
    text: PreprocessedText
    intent: IntentResult
    entities: Entities

    @property
    def has_strong_values(self) -> bool:
        e = self.entities
        strong = {k for k in e.slots if k not in WEAK_SLOTS}
        return bool(strong or e.fund_matches or e.choice is not None or e.bare_numbers)


class NLUPipeline:
    def __init__(self, fund_aliases: dict[str, list[str]]):
        self.classifier = IntentClassifier()
        self.extractor = EntityExtractor(fund_aliases)

    def parse(self, text: str, ctx: ExtractionContext) -> NLUResult:
        pre = normalise(text)
        intent = self.classifier.predict(pre.norm)
        entities = self.extractor.extract(pre.norm, ctx)
        return NLUResult(pre, intent, entities)


__all__ = ["NLUPipeline", "NLUResult", "ExtractionContext", "FAQRetriever", "RetrievedArticle",
           "normalise", "EntityExtractor", "IntentClassifier", "WEAK_SLOTS"]
