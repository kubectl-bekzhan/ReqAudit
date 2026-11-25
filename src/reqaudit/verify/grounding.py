"""Grounding: every quote must be found in the document, otherwise the finding is dropped."""
from __future__ import annotations

import re
from bisect import bisect_right
from functools import lru_cache

from rapidfuzz import fuzz

from reqaudit.models import Document, Finding, Location
from reqaudit.verify.normalize import norm, norm_with_map

FUZZY_CUTOFF = 90.0
MIN_QUOTE_CHARS = 8
REASON_NOT_FOUND = "цитата не найдена в документе"
REASON_TOO_SHORT = "слишком короткая цитата"


@lru_cache(maxsize=16)
def _index(text: str) -> tuple[str, tuple[int, ...]]:
    ndoc, mapping = norm_with_map(text)
    return ndoc, tuple(mapping)


def _block_for(doc: Document, char_start: int):
    starts = [b.location.char_start for b in doc.blocks]
    i = bisect_right(starts, char_start) - 1
    return doc.blocks[i] if i >= 0 else None


_WORD = re.compile(r"[\wЁё]+")


def _words(s: str) -> list[str]:
    return [w.lower().replace("ё", "е") for w in _WORD.findall(re.sub(r"(\*\*|__|`|<br\s*/?>)", " ", s))]


def _same_meaning(quote: str, span: str) -> bool:
    """A fuzzy match may differ in spacing, punctuation and word endings, never in numbers or word stems.

    Stems are compared by common prefix, so 'включено'/'выключено' or 'включаются'/'исключаются' are rejected
    while 'течении'/'течение' is accepted.
    """
    qd, sd = re.findall(r"\d+", norm(quote)), re.findall(r"\d+", norm(span))
    if qd != sd:
        return False
    span_words = _words(span)
    for w in _words(quote):
        if len(w) < 4 or w.isdigit():
            continue
        need = max(4, len(w) - 3)
        if not any(len(_common_prefix(w, s)) >= need for s in span_words):
            return False
    return True


def _common_prefix(a: str, b: str) -> str:
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[:i]


def _match(doc: Document, quote: str) -> tuple[int, int, bool] | None:
    """Return (char_start, char_end, exact) in doc.text."""
    nq = norm(quote)
    if len(nq) < MIN_QUOTE_CHARS:
        return None
    ndoc, mapping = _index(doc.text)
    pos = ndoc.find(nq)
    if pos >= 0:
        return mapping[pos], mapping[pos + len(nq) - 1] + 1, True
    al = fuzz.partial_ratio_alignment(nq, ndoc, score_cutoff=FUZZY_CUTOFF)
    if al is None or al.dest_end <= al.dest_start:
        return None
    start, end = mapping[al.dest_start], mapping[al.dest_end - 1] + 1
    if not _same_meaning(quote, doc.text[start:end]):
        return None
    return start, end, False


def document_text(doc: Document, loc: Location) -> str:
    return " ".join(re.sub(r"(\*\*|__|`|<br\s*/?>)", " ", doc.text[loc.char_start:loc.char_end]).split())


def locate(doc: Document, quote: str) -> Location | None:
    m = _match(doc, quote)
    if m is None:
        return None
    char_start, char_end, _ = m
    block = _block_for(doc, char_start)
    return Location(
        section_path=block.location.section_path if block else [],
        line_start=doc.text.count("\n", 0, char_start) + 1,
        line_end=doc.text.count("\n", 0, char_end - 1) + 1,
        page=block.location.page if block else None,
        char_start=char_start,
        char_end=char_end,
    )


def ground(doc: Document, findings: list[Finding]) -> tuple[list[Finding], list[Finding]]:
    kept: list[Finding] = []
    dropped: list[Finding] = []
    for f in findings:
        if f.location is not None:
            kept.append(f)
            continue
        if len(norm(f.quote)) < MIN_QUOTE_CHARS:
            dropped.append(f.model_copy(update={"dropped_reason": REASON_TOO_SHORT}))
            continue
        m = _match(doc, f.quote)
        if m is None:
            dropped.append(f.model_copy(update={"dropped_reason": REASON_NOT_FOUND}))
            continue
        loc = locate(doc, f.quote)
        update: dict = {"location": loc}
        if not m[2]:  # fuzzy: show what the document actually says, not the model's wording
            update["quote"] = document_text(doc, loc)
        if f.related_quote:
            rel = locate(doc, f.related_quote)
            update["related_location"] = rel
            if rel is None:
                update["related_quote"] = None
            elif not _match(doc, f.related_quote)[2]:
                update["related_quote"] = document_text(doc, rel)
        kept.append(f.model_copy(update=update))
    return kept, dropped
