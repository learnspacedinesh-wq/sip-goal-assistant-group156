"""Small TF-IDF retriever over the sample SIP knowledge base (Member 1).

Used for FAQ-style questions ("are returns guaranteed?"). Every answer is
returned together with its article id so the reply can cite the source
(e.g. [KB-03]). If the best cosine similarity is below FAQ_MIN_SCORE the
retriever returns nothing and the assistant says it does not know, rather
than making up an answer.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .. import config


@dataclass
class RetrievedArticle:
    article_id: str
    title: str
    answer: str
    score: float


class FAQRetriever:
    def __init__(self, kb_path: Path | None = None, min_score: float | None = None):
        kb_path = kb_path or (config.DATA_DIR / "faq.json")
        self.min_score = config.FAQ_MIN_SCORE if min_score is None else min_score
        self.articles = json.loads(kb_path.read_text(encoding="utf-8"))["articles"]
        docs = [f"{a['title']} {a['question']}" for a in self.articles]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(docs)

    def search(self, query: str) -> RetrievedArticle | None:
        scores = cosine_similarity(self.vectorizer.transform([query]), self.matrix)[0]
        best = int(scores.argmax())
        if scores[best] < self.min_score:
            return None
        a = self.articles[best]
        return RetrievedArticle(a["id"], a["title"], a["answer"], float(scores[best]))
