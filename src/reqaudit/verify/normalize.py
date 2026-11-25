"""Aggressive text normalization for quote matching, with a map back to original offsets.

Whitespace is removed entirely: PDF extraction both drops and inserts spaces (e.g. "1 000$и"), so spacing is not
evidence of anything. Markdown markup, table pipes and <br> are removed; quotes, dashes and ё are unified.
"""
from __future__ import annotations

import re

_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_DROP = set("`|#*")
_QUOTES = set("«»“”„‟\"″")
_DASHES = set("‐‑‒–—―−-")


def norm_with_map(s: str) -> tuple[str, list[int]]:
    out: list[str] = []
    idx: list[int] = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "<" and (m := _BR.match(s, i)):
            i = m.end()
            continue
        if s.startswith("__", i):
            i += 2
            continue
        if ch in _DROP or ch.isspace():
            i += 1
            continue
        if ch in _QUOTES:
            mapped = '"'
        elif ch in _DASHES:
            mapped = "-"
        elif ch in "ёЁ":
            mapped = "е"
        else:
            mapped = ch.lower()
        for c in mapped:
            out.append(c)
            idx.append(i)
        i += 1
    return "".join(out), idx


def norm(s: str) -> str:
    return norm_with_map(s)[0]
