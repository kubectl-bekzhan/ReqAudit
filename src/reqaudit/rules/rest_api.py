"""REST contract lint: only runs when the document describes an HTTP API."""
from __future__ import annotations

import re
from collections import defaultdict

from reqaudit.models import BlockKind, Document, Finding, Requirement
from reqaudit.rules.common import block_finding, lexicon, make, span_location

_METHOD = re.compile(r"^\**(GET|DELETE|HEAD)\**$")
_CODE = re.compile(r"(?<!\d)([1-5]\d{2})(?!\d)")
_HEAD_CODE = re.compile(r"^\**([1-5]\d{2})\b")
_ERROR_JSON = re.compile(r'"(?:result|status)"\s*:\s*"(?:ERROR|FAIL\w*)"|"error"\s*:', re.IGNORECASE)
_PROD_EMPTY = re.compile(r"Prod\s*:\s*[—–-]+", re.IGNORECASE)
_PARAM_HDR = re.compile(r"^(parameter|параметр|поле|field)$", re.IGNORECASE)
_FORMAT_HDR = re.compile(r"^(format|формат|тип|type)$", re.IGNORECASE)


def api_start(doc: Document) -> int | None:
    m = re.search(lexicon()["api_signs"], doc.text, flags=re.IGNORECASE)
    return m.start() if m else None


def _cells(text: str) -> list[str]:
    return [c.strip() for c in text.split(" | ")]


def _get_mutation(doc, reqs, rows):
    verbs = re.compile(lexicon()["mutation_verbs"], re.IGNORECASE)
    out = []
    for b in rows:
        cells = _cells(b.text)
        if len(cells) >= 2 and _METHOD.match(cells[1].strip()):
            method = cells[1].strip("*")
            section_rows = [r for r in rows if r.location.section_path == b.location.section_path]
            evidence = [r.text for r in section_rows if verbs.search(r.text) and r is not b]
            if evidence:
                ev = re.sub(r"\s+", " ", evidence[0])[:80]
                out.append(block_finding("API-GET-MUTATION", f"{cells[0].strip('*')} | {method}", b, reqs,
                                         method=method, evidence=f"«{ev}»"))
    return out


def _status(doc, reqs, start_at: int):
    described: dict[str, object] = {}
    for b in doc.blocks:
        if b.kind == BlockKind.HEADING and (m := _HEAD_CODE.match(b.text)):
            described.setdefault(m.group(1), b)
    if not described:
        return []
    out, reported = [], set()
    for b in doc.blocks:
        if b.kind in (BlockKind.HEADING, BlockKind.CODE) or b.location.char_start < start_at:
            continue
        for m in _CODE.finditer(b.text):
            code = m.group(1)
            if code in described or code in reported:
                continue
            reported.add(code)
            start = doc.text.find(code, b.location.char_start, b.location.char_end)
            sentence = re.split(r"(?<=[.!?])\s+", b.text)
            quote = next((s for s in sentence if code in s), b.text)[:160]
            loc = span_location(doc, start, start + 3) if start >= 0 else b.location
            out.append(make("API-STATUS-MISMATCH", quote, loc, reqs, code=code))
    return out


def _error_under_2xx(doc, reqs):
    out = []
    for b in doc.blocks:
        if b.kind != BlockKind.CODE or not _ERROR_JSON.search(b.text):
            continue
        heads = [h for h in b.location.section_path if _HEAD_CODE.match(h)]
        if heads and heads[-1].startswith("2"):
            code = _HEAD_CODE.match(heads[-1]).group(1)
            line = next(ln for ln in b.text.splitlines() if _ERROR_JSON.search(ln))
            start = doc.text.find(line, b.location.char_start)
            loc = span_location(doc, start, start + len(line)) if start >= 0 else b.location
            out.append(make("API-ERROR-UNDER-2XX", line.strip(), loc, reqs, code=code))
    return out


def _type_mismatch(doc, reqs, rows):
    formats: dict[str, dict[str, object]] = defaultdict(dict)
    for b in rows:
        hdr = [h.strip("*`") for h in (b.table_header or [])]
        pi = next((i for i, h in enumerate(hdr) if _PARAM_HDR.match(h)), None)
        fi = next((i for i, h in enumerate(hdr) if _FORMAT_HDR.match(h)), None)
        cells = _cells(b.text)
        if pi is None or fi is None or max(pi, fi) >= len(cells):
            continue
        name, fmt = cells[pi].strip("`* "), cells[fi].strip("`* ").lower()
        if name and fmt:
            formats[name].setdefault(fmt, b)
    out = []
    for name, by_fmt in formats.items():
        if len(by_fmt) > 1:
            last = list(by_fmt.values())[-1]
            quote = " | ".join(c.strip("`*") for c in _cells(last.text)[:2])
            out.append(block_finding("API-TYPE-MISMATCH", quote, last, reqs, name=name,
                                     formats=", ".join(sorted(by_fmt))))
    return out


def _missing_prod(doc, reqs):
    return [make("API-MISSING-PROD", m.group(0), span_location(doc, m.start(), m.end()), reqs)
            for m in _PROD_EMPTY.finditer(doc.text)]


def check(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    start = api_start(doc)
    if start is None:
        return []
    rows = [b for b in doc.blocks if b.kind == BlockKind.TABLE_ROW]
    return (_get_mutation(doc, reqs, rows) + _status(doc, reqs, start) + _error_under_2xx(doc, reqs)
            + _type_mismatch(doc, reqs, rows) + _missing_prod(doc, reqs))
