"""Ingest: file -> Document. Stub until Task 1/2."""
import hashlib
from collections.abc import Callable
from pathlib import Path

from reqaudit.models import Diagnostic, DiagnosticCode, Document, IngestError

OcrFn = Callable[[bytes], str]


def load(path: Path, *, ocr: OcrFn | None = None) -> Document:
    if not path.is_file():
        raise IngestError(Diagnostic(code=DiagnosticCode.NOT_FOUND, message=f"Файл не найден: {path}",
                                     hint="Проверьте путь к файлу требований."))
    data = path.read_bytes()
    text = data.decode("utf-8", errors="replace")
    return Document(source_path=str(path), source_sha256=hashlib.sha256(data).hexdigest(), title=path.name,
                    format="md", text=text, blocks=[])
