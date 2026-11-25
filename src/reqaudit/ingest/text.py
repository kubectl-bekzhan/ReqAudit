"""Shared helpers: decoding text files and building a Document from markdown."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

from charset_normalizer import from_bytes

from reqaudit.ingest.blocks import parse_markdown
from reqaudit.models import BlockKind, Diagnostic, DiagnosticCode, Document, IngestError

MIN_CHARS = 200


def decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    best = from_bytes(data).best()
    if best is None:
        raise IngestError(Diagnostic(code=DiagnosticCode.BAD_ENCODING,
                                     message="Не удалось определить кодировку текста.",
                                     hint="Сохраните файл в UTF-8 и повторите проверку."))
    return str(best)


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def build_document(path: Path, data: bytes, text: str, fmt: Literal["md", "txt", "pdf", "docx"], *,
                   page_of_line: dict[int, int] | None = None, ocr_used: bool = False,
                   warnings: list[str] | None = None) -> Document:
    text = normalize_newlines(text)
    if sum(1 for ch in text if not ch.isspace()) < MIN_CHARS:
        raise IngestError(Diagnostic(code=DiagnosticCode.TOO_SHORT,
                                     message="В документе слишком мало текста для анализа требований.",
                                     hint="Проверьте, что передан полный документ требований."))
    blocks = parse_markdown(text, page_of_line=page_of_line, line_mode=(fmt == "txt"))
    title = next((b.text for b in blocks if b.kind == BlockKind.HEADING), path.stem)
    return Document(source_path=str(path), source_sha256=hashlib.sha256(data).hexdigest(), title=title,
                    format=fmt, text=text, blocks=blocks, ocr_used=ocr_used, warnings=warnings or [])


def load_text(path: Path, data: bytes, fmt: Literal["md", "txt"]) -> Document:
    return build_document(path, data, decode(data), fmt)
