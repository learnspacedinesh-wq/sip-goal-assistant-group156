"""Hybrid intent classifier (Member 1).

Stage 1 - high-precision rules for short, closed-class replies (yes / no /
          restart / greet / bye). These are where a statistical model trained
          on ~200 examples is least reliable and where a mistake is costly
          (e.g. treating "no" as "yes" before submitting a SIP).
Stage 2 - TF-IDF (word 1-2 grams + character 2-4 grams) + Logistic Regression
          trained on data/nlu/intent_train.json. Character n-grams make it
          tolerant to typos such as "retirment" or "sipp".
If the model's top probability is below INTENT_CONFIDENCE_THRESHOLD the
intent is reported as "unknown" and the dialogue manager decides from
context (entities present -> treat as inform; otherwise clarify).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from .. import config

RULES: list[tuple[str, re.Pattern]] = [
    ("goodbye", re.compile(r"^(bye|goodbye|exit|quit|see you)\b|\bbye$|\b(that'?s all|that is all)$")),
    ("affirm", re.compile(r"^(yes|yeah|yep|yup|y|sure|ok|okay|confirm|go ahead|proceed|please do|do it|"
                          r"sounds good|correct|that's right|absolutely|retry|try again)\b[\w\s,.']{0,20}$")),
    ("deny", re.compile(r"^(no|nope|n|cancel|don't|do not|not now|not yet|stop|wait|hold on)\b[\w\s,.']{0,15}$")),
    ("restart", re.compile(r"\b(start over|start again|restart|reset|begin again|start from scratch|clear everything|new plan)\b")),
    ("greet", re.compile(r"^(hi|hello|hey|good (morning|afternoon|evening)|namaste)\b[\w\s,.']{0,20}$")),
]


@dataclass
class IntentResult:
    intent: str
    confidence: float
    source: str  # "rule" | "model" | "fallback"


class IntentClassifier:
    def __init__(self, train_path: Path | None = None, threshold: float | None = None):
        self.threshold = config.INTENT_CONFIDENCE_THRESHOLD if threshold is None else threshold
        train_path = train_path or (config.DATA_DIR / "nlu" / "intent_train.json")
        texts, labels = self._load(train_path)
        self.labels = sorted(set(labels))
        self.model = Pipeline([
            ("features", FeatureUnion([
                ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)),
            ])),
            ("clf", LogisticRegression(C=10.0, max_iter=2000, random_state=config.RANDOM_SEED)),
        ])
        self.model.fit(texts, labels)

    @staticmethod
    def _load(path: Path) -> tuple[list[str], list[str]]:
        data = json.loads(path.read_text(encoding="utf-8"))
        texts, labels = [], []
        for intent, examples in data.items():
            if intent.startswith("_"):
                continue
            texts.extend(examples)
            labels.extend([intent] * len(examples))
        return texts, labels

    def predict(self, norm_text: str) -> IntentResult:
        text = norm_text.strip()
        if not text:
            return IntentResult("unknown", 0.0, "fallback")
        for intent, pattern in RULES:
            if pattern.search(text):
                return IntentResult(intent, 1.0, "rule")
        probs = self.model.predict_proba([text])[0]
        best = int(probs.argmax())
        intent, conf = self.model.classes_[best], float(probs[best])
        if conf < self.threshold:
            return IntentResult("unknown", conf, "fallback")
        return IntentResult(intent, conf, "model")
