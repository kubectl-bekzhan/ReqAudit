"""OCR for scanned PDFs: the whole PDF is sent to Claude as a document block (it reads pages natively)."""
from __future__ import annotations

import base64

import pymupdf

from reqaudit.ingest.pdf import MAX_OCR_BYTES, MAX_OCR_PAGES
from reqaudit.models import Diagnostic, DiagnosticCode, IngestError

SYSTEM = ("Ты — система распознавания документов. Перепиши текст документа дословно в markdown: заголовки как "
          "заголовки, списки как списки, таблицы как markdown-таблицы. Ничего не добавляй, не исправляй и не "
          "комментируй.")


async def ocr_pdf(llm, data: bytes) -> str:
    pages = pymupdf.open(stream=data, filetype="pdf").page_count
    if len(data) > MAX_OCR_BYTES or pages > MAX_OCR_PAGES:
        raise IngestError(Diagnostic(code=DiagnosticCode.TOO_LARGE,
                                     message="Скан слишком большой для распознавания (>32 МБ или >600 стр.).",
                                     hint="Разделите документ на части."))
    content = [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": base64.standard_b64encode(data).decode()}},
        {"type": "text", "text": "Распознай документ."},
    ]
    return await llm.text("ocr", system=SYSTEM, content=content)
