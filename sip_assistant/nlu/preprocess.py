"""Input preprocessing (Member 1).

Turns raw user text into a normalised string that the entity extractor and
the intent classifier can rely on:
  * Unicode / currency normalisation  (₹, Rs., INR  ->  "rs")
  * Indian digit grouping removal     (1,50,000     ->  150000)
  * Shorthand expansion               (5k, 25L, 2cr ->  5 thousand, 25 lakh, 2 crore)
  * Number words to digits            (twenty five  ->  25, a decade -> 10 years)
  * Light spelling correction for domain words (retirment -> retirement)
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass

UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
UNIT_WORDS = {"year", "years", "month", "months", "lakh", "crore", "thousand", "hundred"}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
        "seventy": 70, "eighty": 80, "ninety": 90}

# Words the assistant cares about. Misspellings close to these get corrected.
DOMAIN_VOCAB = [
    "retirement", "education", "wedding", "marriage", "vacation", "emergency",
    "conservative", "moderate", "aggressive", "monthly", "investment",
    "invest", "target", "corpus", "years", "months", "thousand", "lakh",
    "crore", "daughter", "children", "college", "house", "balanced",
    "bluechip", "sensex", "nifty", "flexi", "instead", "actually", "change",
    "increase", "decrease", "reduce", "modify", "status", "confirm", "cancel",
]


@dataclass
class PreprocessedText:
    raw: str
    norm: str
    tokens: list[str]


def _words_to_numbers(text: str) -> str:
    """Replace simple English number words ('twenty five') with digits."""
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in TENS:
            value = TENS[tok]
            if i + 1 < len(tokens) and tokens[i + 1] in UNITS and UNITS[tokens[i + 1]] < 10:
                value += UNITS[tokens[i + 1]]
                i += 1
            out.append(str(value))
        elif tok in UNITS:
            # "one" is often a pronoun ("the second one"), so only convert it
            # when a unit follows ("one year", "one lakh").
            nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
            if tok == "one" and nxt not in UNIT_WORDS:
                out.append(tok)
            else:
                out.append(str(UNITS[tok]))
        else:
            out.append(tok)
        i += 1
    return " ".join(out)


def _spell_correct(tokens: list[str]) -> list[str]:
    corrected = []
    for tok in tokens:
        if len(tok) >= 6 and tok.isalpha() and tok not in DOMAIN_VOCAB:
            match = difflib.get_close_matches(tok, DOMAIN_VOCAB, n=1, cutoff=0.86)
            corrected.append(match[0] if match else tok)
        else:
            corrected.append(tok)
    return corrected


def normalise(text: str) -> PreprocessedText:
    raw = text or ""
    t = unicodedata.normalize("NFKC", raw)
    t = t.replace("₹", " rs ").replace("’", "'").lower()
    t = re.sub(r"\brupees?\b|\binr\b|\brs\b\.?", " rs ", t)
    t = re.sub(r"(?<=\d),(?=\d)", "", t)                  # 1,50,000 -> 150000
    t = re.sub(r"(?<=\d)-(?=(year|yr|month))", " ", t)   # 10-year -> 10 year
    t = re.sub(r"\ba decade\b", "10 years", t)
    t = re.sub(r"\bhalf a year\b", "6 months", t)
    t = re.sub(r"\b(in|within|after|for) a year\b", r"\1 1 year", t)
    t = re.sub(r"\bnext year\b", "in 1 year", t)
    # shorthand multipliers attached to digits
    t = re.sub(r"(\d+(?:\.\d+)?)\s*k\b", r"\1 thousand", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(?:l|lac|lacs|lakhs|lakh)\b", r"\1 lakh", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(?:cr|crores|crore)\b", r"\1 crore", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(?:mn|million)\b", r"\1 million", t)
    t = re.sub(r"\b(yrs|yr)\b", "years", t)
    t = re.sub(r"\b(mos|mths|mnths)\b", "months", t)
    t = re.sub(r"[!?;]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = _words_to_numbers(t)
    tokens = _spell_correct(re.findall(r"[a-z]+|\d+(?:\.\d+)?|[^\sa-z\d]", t))
    # rebuild normalised text from corrected tokens only where words changed
    for original, fixed in zip(re.findall(r"[a-z]+|\d+(?:\.\d+)?|[^\sa-z\d]", t), tokens):
        if original != fixed:
            t = re.sub(rf"\b{re.escape(original)}\b", fixed, t)
    return PreprocessedText(raw=raw, norm=t, tokens=tokens)
