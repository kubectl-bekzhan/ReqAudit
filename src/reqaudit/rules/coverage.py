"""NFR-COVERAGE and FIN-CURRENCY: generic coverage checks of the requirement set."""
from __future__ import annotations

import re
import unicodedata

from reqaudit.models import BlockKind, Document, Finding, Requirement
from reqaudit.rules.common import block_finding, lexicon, make, span_location


def _nfr(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    lx = lexicon()
    head = next((b for b in doc.blocks if b.kind == BlockKind.HEADING
                 and re.search(lx["nfr_section"], b.text, re.IGNORECASE)), None)
    if head is None:
        return []
    body = [b for b in doc.blocks if b.kind != BlockKind.HEADING and head.text in b.location.section_path]
    if not body:
        return []
    text = " ".join(b.text for b in body)
    missing = [cat for cat, rx in lx["nfr_categories"].items() if not re.search(rx, text, re.IGNORECASE)]
    if not missing:
        return []
    f = block_finding("NFR-COVERAGE", body[0].text, body[0], reqs, missing=", ".join(missing))
    return [f]


def _money_spans(text: str) -> list[tuple[int, int]]:
    words = re.compile(lexicon()["money_words"], re.IGNORECASE)
    spans = []
    for m in re.finditer(r"\d[\d\s.,]*\d|\d", text):
        tail = text[m.end():m.end() + 12]
        sym = tail.lstrip()[:1]
        if sym and unicodedata.category(sym) == "Sc":
            spans.append((m.start(), m.end() + len(tail) - len(tail.lstrip()) + 1))
        elif (w := words.match(tail.lstrip())):
            spans.append((m.start(), m.end() + len(tail) - len(tail.lstrip()) + w.end()))
    return spans


def _currency(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    if re.search(lexicon()["currency_markers"], doc.text, re.IGNORECASE):
        return []
    for r in reqs:
        lo, hi = r.location.char_start, r.location.char_end
        spans = _money_spans(doc.text[lo:hi])
        if spans:
            s, e = spans[0]
            f = make("FIN-CURRENCY", doc.text[lo + s:lo + e], span_location(doc, lo + s, lo + e), reqs)
            return [f.model_copy(update={"category": "fintech"})]
    return []


def check(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    return _nfr(doc, reqs) + _currency(doc, reqs)
