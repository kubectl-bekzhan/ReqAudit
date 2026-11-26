"""Structural requirement candidates: list items, table rows and substantive paragraphs."""
from __future__ import annotations

from pydantic import BaseModel

from reqaudit.models import BlockKind, Document, Location
from reqaudit.segment.ids import find_doc_id

MIN_PARAGRAPH_WORDS = 3


class Candidate(BaseModel):
    block_ids: list[str]
    text: str
    doc_id: str | None
    section_path: list[str]
    location: Location


def candidates(doc: Document) -> list[Candidate]:
    out: list[Candidate] = []
    for b in doc.blocks:
        if b.kind == BlockKind.HEADING:
            continue
        if b.kind == BlockKind.CODE:
            prev = out[-1] if out else None
            if prev and prev.section_path == b.location.section_path:
                prev.text = f"{prev.text}\n{b.text}"
                prev.block_ids.append(b.id)
                prev.location = prev.location.model_copy(update={"line_end": b.location.line_end,
                                                                  "char_end": b.location.char_end})
            continue
        if b.kind == BlockKind.PARAGRAPH and len(b.text.split()) < MIN_PARAGRAPH_WORDS:
            continue
        doc_id = find_doc_id(b.text)
        if doc_id and doc_id.isdigit() and b.location.section_path:  # "1." repeats in every list: add context
            doc_id = f"{b.location.section_path[-1]}, п. {doc_id}"
        out.append(Candidate(block_ids=[b.id], text=b.text, doc_id=doc_id,
                             section_path=b.location.section_path, location=b.location))
    return out
