"""Grounding: every quote must be found in the document, otherwise the finding is dropped."""
from __future__ import annotations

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


def locate(doc: Document, quote: str) -> Location | None:
    nq = norm(quote)
    if len(nq) < MIN_QUOTE_CHARS:
        return None
    ndoc, mapping = _index(doc.text)
    pos = ndoc.find(nq)
    if pos >= 0:
        s, e = pos, pos + len(nq)
    else:
        al = fuzz.partial_ratio_alignment(nq, ndoc, score_cutoff=FUZZY_CUTOFF)
        if al is None or al.dest_end <= al.dest_start:
            return None
        s, e = al.dest_start, al.dest_end
    char_start, char_end = mapping[s], mapping[e - 1] + 1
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
        loc = locate(doc, f.quote)
        if loc is None:
            dropped.append(f.model_copy(update={"dropped_reason": REASON_NOT_FOUND}))
        else:
            kept.append(f.model_copy(update={"location": loc}))
    return kept, dropped
