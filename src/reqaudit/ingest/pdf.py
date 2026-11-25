"""PDF -> markdown Document. Scanned PDFs go to an optional OCR function, otherwise NO_TEXT."""
from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pymupdf
import pymupdf4llm

from reqaudit.ingest.text import build_document
from reqaudit.models import Diagnostic, DiagnosticCode, Document, IngestError

MIN_CHARS_PER_PAGE = 50
MAX_OCR_BYTES = 32 * 1024 * 1024
MAX_OCR_PAGES = 600
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)


def _err(code: DiagnosticCode, message: str, hint: str) -> IngestError:
    return IngestError(Diagnostic(code=code, message=message, hint=hint))


def load_pdf(path: Path, data: bytes, ocr: Callable[[bytes], str] | None) -> Document:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:  # pymupdf raises several exception types for broken files
        raise _err(DiagnosticCode.CORRUPTED, f"PDF повреждён и не открывается ({type(e).__name__}).",
                   "Пересохраните документ в PDF или передайте исходный MD/DOCX.") from e
    if doc.needs_pass:
        raise _err(DiagnosticCode.ENCRYPTED, "PDF защищён паролем.", "Снимите защиту паролем и повторите проверку.")
    if doc.page_count == 0:
        raise _err(DiagnosticCode.CORRUPTED, "В PDF нет ни одной страницы.", "Проверьте, что файл не повреждён.")

    try:
        image_pages = sum(1 for page in doc if len(page.get_text().strip()) < MIN_CHARS_PER_PAGE)
    except Exception as e:
        raise _err(DiagnosticCode.CORRUPTED, "Не удалось прочитать страницы PDF.",
                   "Пересохраните документ в PDF.") from e

    if image_pages > doc.page_count / 2:
        if ocr is None:
            raise _err(DiagnosticCode.NO_TEXT, "В PDF нет текстового слоя (похоже на скан или пустые страницы).",
                       "Включите распознавание (без флага --no-ocr) или передайте документ с текстом.")
        if len(data) > MAX_OCR_BYTES or doc.page_count > MAX_OCR_PAGES:
            raise _err(DiagnosticCode.TOO_LARGE, "Скан слишком большой для распознавания (>32 МБ или >600 стр.).",
                       "Разделите документ на части.")
        text = ocr(data)
        return build_document(path, data, text, "pdf", ocr_used=True,
                              warnings=["Текст получен распознаванием скана: возможны неточности цитат."])

    chunks = pymupdf4llm.to_markdown(doc, page_chunks=True, use_ocr=False, header=False, footer=False)
    return _assemble(path, data, chunks)


def _assemble(path: Path, data: bytes, chunks: list[dict]) -> Document:
    lines: list[str] = []
    page_of_line: dict[int, int] = {}
    for page_no, chunk in enumerate(chunks, start=1):
        for ln in _BR.sub(" ", chunk["text"]).split("\n"):
            page_of_line[len(lines)] = page_no
            lines.append(ln)
        page_of_line[len(lines)] = page_no
        lines.append("")
    return build_document(path, data, "\n".join(lines), "pdf", page_of_line=page_of_line)
