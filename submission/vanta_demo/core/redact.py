"""Redaction that runs before any text could reach a cloud model.

Records only what kind of thing was masked and how often, never the value.
"""
from __future__ import annotations

import re
from collections import Counter

from .observation import Element

MASK = "‹masked›"


def _luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


_VD = [[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],
       [4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],
       [8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0]]
_VP = [[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],
       [9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]]


def _verhoeff_ok(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _VD[c][_VP[i % 8][int(ch)]]
    return c == 0


def _aadhaar(m: re.Match) -> str | None:
    return MASK if _verhoeff_ok(re.sub(r"\D", "", m.group(0))) else None


def _card(m: re.Match) -> str | None:
    digits = re.sub(r"\D", "", m.group(0))
    return MASK if 13 <= len(digits) <= 19 and _luhn_ok(digits) else None


# (kind, pattern, replacement or callable returning replacement/None to keep)
_RULES: list[tuple[str, re.Pattern, object]] = [
    ("api_key", re.compile(r"\b(?:gsk_|sk-|sk_live_|AIza|xox[bp]-|ghp_|github_pat_)[A-Za-z0-9_\-]{12,}"), MASK),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), MASK),
    ("card", re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), _card),
    ("phone", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"), MASK),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), MASK),
    ("aadhaar", re.compile(r"(?<!\d)[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"), _aadhaar),
    ("otp", re.compile(r"(?i)\b(otp|code|pin)\b(\W{0,3})(\d{4,8})\b"), lambda m: f"{m.group(1)}{m.group(2)}{MASK}"),
]


def redact_text(text: str, counter: Counter | None = None) -> str:
    counter = counter if counter is not None else Counter()
    for kind, pat, rep in _RULES:
        def sub(m: re.Match, kind=kind, rep=rep):
            out = rep(m) if callable(rep) else rep
            if out is None:
                return m.group(0)
            counter[kind] += 1
            return out
        text = pat.sub(sub, text)
    return text


def redact_elements(elements: list[Element], counter: Counter) -> None:
    """In place: password fields lose their value; every name/value gets the text rules."""
    for e in elements:
        if "password" in e.states:
            if e.value:
                counter["password_field"] += 1
            e.value = MASK if e.value else ""
        e.name = redact_text(e.name, counter)
        e.value = redact_text(e.value, counter)


def as_list(counter: Counter) -> list[dict]:
    return [{"kind": k, "count": v} for k, v in sorted(counter.items())]
