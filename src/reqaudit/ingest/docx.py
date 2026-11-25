"""DOCX -> markdown Document (headings, list items, paragraphs and tables, in body order)."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from reqaudit.ingest.text import build_document
from reqaudit.models import Diagnostic, DiagnosticCode, Document, IngestError

_HEADING_STYLE = re.compile(r"^(?:Heading|Заголовок)\s*(\d)", re.IGNORECASE)


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "/")


def _paragraph_md(p: Paragraph) -> str:
    text = p.text.strip()
    if not text:
        return ""
    style = (p.style.name if p.style is not None else "") or ""
    if m := _HEADING_STYLE.match(style):
        return "#" * int(m.group(1)) + " " + text
    if style.lower() == "title":
        return "# " + text
    if "list" in style.lower():
        return "* " + text
    return text


def _table_md(t: Table) -> str:
    rows = [[_cell(c.text) for c in r.cells] for r in t.rows]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def load_docx(path: Path, data: bytes) -> Document:
    try:
        d = DocxDocument(str(path))
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise IngestError(Diagnostic(code=DiagnosticCode.CORRUPTED,
                                     message=f"DOCX повреждён и не открывается ({type(e).__name__}).",
                                     hint="Пересохраните документ в Word или передайте PDF/MD.")) from e
    parts: list[str] = []
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            md = _paragraph_md(Paragraph(child, d))
        elif tag == "tbl":
            md = _table_md(Table(child, d))
        else:
            continue
        if md:
            parts.append(md)
    return build_document(path, data, "\n\n".join(parts), "docx")
