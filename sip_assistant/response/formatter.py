"""Number formatting helpers for Indian users (Member 4)."""
from __future__ import annotations


def indian_grouping(n: int) -> str:
    """1234567 -> '12,34,567' (lakh / crore grouping)."""
    s = str(abs(int(n)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if n < 0 else "") + s


def inr(value: float) -> str:
    return "₹" + indian_grouping(round(value))


def inr_short(value: float) -> str:
    """Human-friendly amount: ₹8,000 / ₹25 lakh / ₹1.52 crore."""
    v = float(value)
    if v >= 1e7:
        return f"₹{v / 1e7:.2f}".rstrip("0").rstrip(".") + " crore"
    if v >= 1e5:
        return f"₹{v / 1e5:.2f}".rstrip("0").rstrip(".") + " lakh"
    return inr(v)


def format_horizon(months: int) -> str:
    years, rem = divmod(int(months), 12)
    parts = []
    if years:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if rem:
        parts.append(f"{rem} month{'s' if rem != 1 else ''}")
    return " ".join(parts) or "0 months"


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"
