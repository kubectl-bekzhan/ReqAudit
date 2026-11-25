"""Ingest: file -> Document. Any problem with the input becomes an IngestError carrying a Diagnostic."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from reqaudit.ingest.detect import sniff
from reqaudit.ingest.docx import load_docx
from reqaudit.ingest.pdf import load_pdf
from reqaudit.ingest.text import load_text
from reqaudit.models import Diagnostic, DiagnosticCode, Document, IngestError

OcrFn = Callable[[bytes], str]


def load(path: Path, *, ocr: OcrFn | None = None) -> Document:
    path = Path(path)
    if not path.is_file():
        raise IngestError(Diagnostic(code=DiagnosticCode.NOT_FOUND, message=f"Файл не найден: {path}",
                                     hint="Проверьте путь к файлу требований."))
    data = path.read_bytes()
    if not data.strip():
        raise IngestError(Diagnostic(code=DiagnosticCode.EMPTY, message="Файл пустой.",
                                     hint="Передайте файл с текстом требований."))
    fmt = sniff(path)
    if fmt == "pdf":
        return load_pdf(path, data, ocr)
    if fmt == "docx":
        return load_docx(path, data)
    return load_text(path, data, fmt)
