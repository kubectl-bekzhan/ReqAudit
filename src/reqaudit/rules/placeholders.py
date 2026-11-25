"""PH-EMPTY / PH-CHECKBOX / PH-SIGNOFF: unfinished content anywhere in the document."""
from __future__ import annotations

import re

from reqaudit.models import BlockKind, Document, Finding, Requirement
from reqaudit.rules.common import block_finding, lexicon, make, span_location

_CHECKBOX = re.compile(r"Да\s*/\s*Нет", re.IGNORECASE)


def check(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    lx = lexicon()
    out: list[Finding] = []
    for p in lx["placeholders"]:
        for m in re.finditer(p, doc.text, flags=re.IGNORECASE):
            out.append(make("PH-EMPTY", m.group(0), span_location(doc, m.start(), m.end()), reqs))
    standalone = [re.compile(p, re.IGNORECASE) for p in lx["standalone_placeholders"]]
    for b in doc.blocks:
        if b.kind in (BlockKind.PARAGRAPH, BlockKind.LIST_ITEM) and any(rx.match(b.text) for rx in standalone):
            out.append(block_finding("PH-EMPTY", b.text.strip(" ."), b, reqs))

    empty = {v.lower() for v in lx["empty_values"]}
    rows = [b for b in doc.blocks if b.kind == BlockKind.TABLE_ROW]
    for b in rows:
        cells = [c.strip() for c in b.text.split(" | ")]
        if len(cells) == 2 and cells[0] and cells[1].strip("*").lower() in empty and cells[1] != "":
            label = cells[0].strip("*")
            out.append(block_finding("PH-EMPTY", f"{label} | {cells[1]}", b, reqs, match=f"{label}: {cells[1]}"))
        elif cells and all(not c for c in cells) and b.table_header:
            header = " | ".join(h.strip("*") for h in b.table_header)
            hdr_line_start = doc.text.rfind("\n", 0, doc.text.rfind("\n", 0, b.location.char_start - 1)) + 1
            out.append(make("PH-SIGNOFF", header, span_location(doc, hdr_line_start, b.location.char_end), reqs))

    unchecked = [b for b in rows if _CHECKBOX.search(b.text)]
    if len(unchecked) >= 2:
        first, last = unchecked[0], unchecked[-1]
        loc = span_location(doc, first.location.char_start, last.location.char_end)
        out.append(make("PH-CHECKBOX", first.text.split(" | ")[0].strip("*"), loc, reqs, count=len(unchecked)))
    return out
