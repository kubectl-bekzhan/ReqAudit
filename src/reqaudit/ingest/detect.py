"""Format detection by content signature (extension is only a hint)."""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Literal

from reqaudit.models import Diagnostic, DiagnosticCode, IngestError

Format = Literal["pdf", "docx", "md", "txt"]


def _looks_binary(head: bytes) -> bool:
    if b"\x00" in head:
        return True
    controls = sum(1 for b in head if b < 32 and b not in (9, 10, 12, 13))
    return controls > max(1, len(head) // 10)


def sniff(path: Path) -> Format:
    with path.open("rb") as fh:
        head = fh.read(4096)
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as z:
                if "word/document.xml" in z.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            if path.suffix.lower() == ".docx":
                raise IngestError(Diagnostic(code=DiagnosticCode.CORRUPTED,
                                             message="DOCX повреждён: архив не читается.",
                                             hint="Пересохраните документ в Word или передайте PDF/MD.")) from None
        raise IngestError(Diagnostic(code=DiagnosticCode.UNSUPPORTED_FORMAT,
                                     message="Архив не является документом Word (DOCX).",
                                     hint="Поддерживаются PDF, DOCX, MD и TXT."))
    if _looks_binary(head):
        raise IngestError(Diagnostic(code=DiagnosticCode.UNSUPPORTED_FORMAT,
                                     message="Файл двоичный и не похож на поддерживаемый документ.",
                                     hint="Поддерживаются PDF, DOCX, MD и TXT. Проверьте, что файл не повреждён."))
    return "md" if path.suffix.lower() in {".md", ".markdown"} else "txt"
