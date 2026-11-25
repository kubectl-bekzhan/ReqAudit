"""Generate binary test fixtures from examples/requirements.md.

Usage: uv run python eval/fixtures/make_fixtures.py [out_dir]   (default: tests/fixtures)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import markdown
import pymupdf
from docx import Document as DocxDocument

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "examples" / "requirements.md"
CSS = "body{font-family:sans-serif;font-size:10pt} table{border-collapse:collapse} td,th{border:1px solid #444;padding:2px}"


def md_to_pdf(md_text: str, out: Path) -> None:
    html = markdown.markdown(md_text, extensions=["tables", "fenced_code"])
    story = pymupdf.Story(html=html, user_css=CSS)
    writer = pymupdf.DocumentWriter(str(out))
    mediabox = pymupdf.paper_rect("a4")
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(mediabox + (36, 36, -36, -36))
        story.draw(dev)
        writer.end_page()
    writer.close()


def md_to_docx(md_text: str, out: Path) -> None:
    doc = DocxDocument()
    table_rows: list[list[str]] = []

    def flush_table() -> None:
        rows = [r for r in table_rows if not all(re.fullmatch(r":?-+:?", c.replace(" ", "")) for c in r if c)]
        if rows:
            t = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
            for i, r in enumerate(rows):
                for j, c in enumerate(r):
                    t.cell(i, j).text = c.replace("**", "")
        table_rows.clear()

    for line in md_text.splitlines():
        s = line.strip()
        if s.startswith("|"):
            table_rows.append([c.strip() for c in s.strip("|").split("|")])
            continue
        flush_table()
        if not s or re.fullmatch(r"-{3,}", s):
            continue
        if m := re.match(r"(#+)\s+(.*)", s):
            doc.add_heading(m.group(2).replace("**", ""), level=min(len(m.group(1)), 9))
        elif m := re.match(r"[*-]\s+(.*)", s):
            doc.add_paragraph(m.group(1).replace("**", ""), style="List Bullet")
        else:
            doc.add_paragraph(s.replace("**", ""))
    flush_table()
    doc.save(str(out))


def pdf_to_scan(src: Path, out: Path) -> None:
    src_doc, scan = pymupdf.open(src), pymupdf.open()
    for page in src_doc:
        pix = page.get_pixmap(dpi=90)
        new = scan.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, stream=pix.tobytes("jpeg", jpg_quality=60))
    scan.save(out)


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    md_text = SRC.read_text(encoding="utf-8")
    pdf = out_dir / "requirements.pdf"
    md_to_pdf(md_text, pdf)
    md_to_docx(md_text, out_dir / "requirements.docx")
    pdf_to_scan(pdf, out_dir / "scan.pdf")
    (out_dir / "corrupted.pdf").write_bytes(b"%PDF-1.7\n" + bytes((i * 37) % 256 for i in range(4000)))
    enc = pymupdf.open(pdf)
    enc.save(out_dir / "encrypted.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    blank = pymupdf.open()
    blank.new_page()
    blank.save(out_dir / "empty.pdf")
    (out_dir / "corrupted.docx").write_bytes(b"PK\x03\x04" + b"\x00" * 200)
    print("fixtures written to", out_dir)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tests" / "fixtures")
