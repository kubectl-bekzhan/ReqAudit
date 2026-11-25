"""AMB-WORD: vague, unverifiable wording inside requirement text."""
from __future__ import annotations

import re

from reqaudit.models import Document, Finding, Requirement
from reqaudit.rules.common import lexicon, make, span_location, word_regex


NUMBER_WINDOW = 20


def check(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    patterns = [word_regex(p) for p in lexicon()["ambiguous"]]
    out: list[Finding] = []
    seen: set[tuple[int, int]] = set()
    for r in reqs:
        lo, hi = r.location.char_start, r.location.char_end
        span = doc.text[lo:hi]
        for rx in patterns:
            for m in rx.finditer(span):
                key = (lo + m.start(), lo + m.end())
                near = span[max(0, m.start() - NUMBER_WINDOW):m.end() + NUMBER_WINDOW]
                if key in seen or re.search(r"\d", near):  # "за 5 секунд или быстрее" is measurable
                    continue
                seen.add(key)
                out.append(make("AMB-WORD", m.group(0), span_location(doc, *key), reqs))
    return out
