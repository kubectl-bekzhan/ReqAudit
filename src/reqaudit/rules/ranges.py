"""RNG-INCL: 'от X до Y' without saying whether the bounds are included."""
from __future__ import annotations

import re

from reqaudit.models import Document, Finding, Requirement
from reqaudit.rules.common import lexicon, make, span_location

_RANGE = re.compile(r"(?<![\wЁё])от\s+(\d[\d\s]*?\d|\d)\s*(?:[^\s\d]{0,6}\s+)?до\s+(\d[\d\s]*?\d|\d)(?!\d)", re.IGNORECASE)
WINDOW = 40


def check(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    inclusive = re.compile(lexicon()["inclusive_markers"], re.IGNORECASE)
    out: list[Finding] = []
    for r in reqs:
        lo, hi = r.location.char_start, r.location.char_end
        span = doc.text[lo:hi]
        for m in _RANGE.finditer(span):
            around = span[max(0, m.start() - WINDOW):m.end() + WINDOW]
            if inclusive.search(around):
                continue
            out.append(make("RNG-INCL", m.group(0), span_location(doc, lo + m.start(), lo + m.end()), reqs))
    return out
