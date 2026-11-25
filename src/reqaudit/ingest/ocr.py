"""OCR for scanned PDFs: the PDF is sent to Claude as document blocks (it reads pages natively), in page chunks."""
from __future__ import annotations

import asyncio
import base64

import pymupdf

from reqaudit.ingest.pdf import MAX_OCR_BYTES, MAX_OCR_PAGES
from reqaudit.models import Diagnostic, DiagnosticCode, IngestError

SYSTEM = ("Ты — система распознавания документов. Перепиши текст документа дословно в markdown: заголовки как "
          "заголовки, списки как списки, таблицы как markdown-таблицы. Ничего не добавляй, не исправляй и не "
          "комментируй.")
PAGES_PER_CALL = 10  # keeps each call's output well under the max_tokens limit


def _chunks(data: bytes) -> list[bytes]:
    src = pymupdf.open(stream=data, filetype="pdf")
    out = []
    for start in range(0, src.page_count, PAGES_PER_CALL):
        part = pymupdf.open()
        part.insert_pdf(src, from_page=start, to_page=min(start + PAGES_PER_CALL, src.page_count) - 1)
        out.append(part.tobytes())
    return out


async def _ocr_chunk(llm, data: bytes) -> str:
    content = [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": base64.standard_b64encode(data).decode()}},
        {"type": "text", "text": "Распознай документ."},
    ]
    return await llm.text("ocr", system=SYSTEM, content=content)


async def ocr_pdf(llm, data: bytes) -> str:
    pages = pymupdf.open(stream=data, filetype="pdf").page_count
    if len(data) > MAX_OCR_BYTES or pages > MAX_OCR_PAGES:
        raise IngestError(Diagnostic(code=DiagnosticCode.TOO_LARGE,
                                     message="Скан слишком большой для распознавания (>32 МБ или >600 стр.).",
                                     hint="Разделите документ на части."))
    parts = await asyncio.gather(*(_ocr_chunk(llm, c) for c in _chunks(data)))
    return "\n\n".join(parts)
