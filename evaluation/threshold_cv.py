"""Choose the intent confidence threshold with 5-fold CV on the TRAINING set only (Member 1).

    python -m evaluation.threshold_cv

The held-out test set is never used here, so the threshold choice does not leak
test information. For each threshold we report the share of predictions that are
correct, wrong-but-confident ("unsafe": the bot would act on a wrong intent) and
rejected as "unknown" (safe: the bot asks / retrieves instead).
"""
from __future__ import annotations

import json

import numpy as np
from sklearn.base import clone
from sklearn.model_selection import StratifiedKFold

from sip_assistant import config
from sip_assistant.nlu import normalise
from sip_assistant.nlu.intent import IntentClassifier

THRESHOLDS = [0.0, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35]


def main():
    texts, labels = IntentClassifier._load(config.DATA_DIR / "nlu" / "intent_train.json")
    texts, labels = [normalise(t).norm for t in texts], np.array(labels)
    base = IntentClassifier().model
    preds, conf = np.empty(len(texts), dtype=object), np.zeros(len(texts))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=config.RANDOM_SEED).split(texts, labels):
        m = clone(base).fit([texts[i] for i in tr], labels[tr])
        p = m.predict_proba([texts[i] for i in te])
        preds[te], conf[te] = m.classes_[p.argmax(1)], p.max(1)
    rows = []
    for th in THRESHOLDS:
        keep = conf >= th
        rows.append({"threshold": th, "correct": float(np.mean((preds == labels) & keep)),
                     "unsafe_error": float(np.mean((preds != labels) & keep)), "unknown": float(np.mean(~keep))})
        print(f"threshold {th:.2f}: correct {rows[-1]['correct']:.3f}  unsafe {rows[-1]['unsafe_error']:.3f}  "
              f"unknown {rows[-1]['unknown']:.3f}")
    faq_rows = faq_threshold()
    out = config.ROOT_DIR / "results" / "threshold_cv.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"intent_threshold_cv": rows, "faq_threshold": faq_rows}, indent=2), encoding="utf-8")


def faq_threshold():
    """FAQ retrieval threshold: compare similarity scores of training FAQ vs out-of-scope utterances.

    A wrong confident answer is worse than "not in my knowledge base", so we prefer the
    threshold that rejects most out-of-scope queries while still answering most FAQs.
    """
    from sip_assistant.nlu import FAQRetriever
    data = json.loads((config.DATA_DIR / "nlu" / "intent_train.json").read_text(encoding="utf-8"))
    retriever = FAQRetriever(min_score=0.0)
    score = {k: [retriever.search(normalise(t).norm).score for t in data[k]] for k in ("faq", "out_of_scope")}
    rows = []
    print("\nFAQ retrieval threshold (training utterances only)")
    for th in (0.15, 0.20, 0.25, 0.30, 0.35):
        answered = float(np.mean([s >= th for s in score["faq"]]))
        false_accept = float(np.mean([s >= th for s in score["out_of_scope"]]))
        rows.append({"threshold": th, "faq_answered": answered, "out_of_scope_accepted": false_accept})
        print(f"threshold {th:.2f}: FAQ answered {answered:.3f}  out-of-scope wrongly answered {false_accept:.3f}")
    return rows


if __name__ == "__main__":
    main()
