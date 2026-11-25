from pathlib import Path

import pytest

from reqaudit.ingest import load
from reqaudit.models import BlockKind, DiagnosticCode, IngestError

FX = Path(__file__).resolve().parents[1] / "fixtures"


def _code(path: Path, **kw) -> DiagnosticCode:
    with pytest.raises(IngestError) as e:
        load(path, **kw)
    return e.value.diagnostic.code


def test_pdf_has_requirements_tables_and_pages():
    doc = load(FX / "requirements.pdf")
    assert doc.format == "pdf"
    assert any("Ф-3" in b.text for b in doc.blocks)
    assert sum(1 for b in doc.blocks if b.kind == BlockKind.TABLE_ROW) >= 3
    assert all(b.location.page for b in doc.blocks)
    assert "<br>" not in doc.text


def test_docx_has_requirement():
    doc = load(FX / "requirements.docx")
    assert doc.format == "docx"
    assert any("Ф-1" in b.text for b in doc.blocks)
    assert any(b.kind == BlockKind.HEADING and b.text == "Функциональные требования" for b in doc.blocks)
    assert sum(1 for b in doc.blocks if b.kind == BlockKind.TABLE_ROW) >= 3


def test_corrupted_pdf():
    assert _code(FX / "corrupted.pdf") == DiagnosticCode.CORRUPTED


def test_corrupted_docx():
    assert _code(FX / "corrupted.docx") == DiagnosticCode.CORRUPTED


def test_encrypted_pdf():
    assert _code(FX / "encrypted.pdf") == DiagnosticCode.ENCRYPTED


def test_empty_pdf():
    assert _code(FX / "empty.pdf") == DiagnosticCode.NO_TEXT


def test_scan_without_ocr_is_no_text():
    assert _code(FX / "scan.pdf") == DiagnosticCode.NO_TEXT


def test_scan_with_ocr_uses_it():
    calls = []

    def fake_ocr(pdf: bytes) -> str:
        calls.append(len(pdf))
        return "# T\n\n" + "* **Ф-1.** текст требования\n" * 20

    doc = load(FX / "scan.pdf", ocr=fake_ocr)
    assert doc.ocr_used is True
    assert calls and calls[0] > 0
    assert any("Ф-1" in b.text for b in doc.blocks)
