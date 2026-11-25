from pathlib import Path

import pytest

from reqaudit.ingest import load
from reqaudit.models import BlockKind, DiagnosticCode, IngestError

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "requirements.md"

LONG_RU = ("Требования к системе уведомлений. Система должна отправлять уведомление клиенту, "
           "когда сумма расходов за месяц достигает установленного порога. Порог задаётся клиентом "
           "в мобильном приложении в разделе настроек карты. ") * 3


def _code(path: Path) -> DiagnosticCode:
    with pytest.raises(IngestError) as e:
        load(path)
    return e.value.diagnostic.code


def test_example_md_loads():
    doc = load(EXAMPLE)
    assert doc.format == "md"
    assert doc.title == "Уведомление о расходах по карте"
    assert len(doc.source_sha256) == 64


def test_empty_file(tmp_path):
    p = tmp_path / "e.md"
    p.write_bytes(b"")
    assert _code(p) == DiagnosticCode.EMPTY


def test_binary_garbage(tmp_path):
    p = tmp_path / "g.bin"
    p.write_bytes(bytes(range(30)))
    assert _code(p) == DiagnosticCode.UNSUPPORTED_FORMAT


def test_cp1251_text_is_decoded(tmp_path):
    p = tmp_path / "ru.txt"
    p.write_bytes(LONG_RU.encode("cp1251"))
    doc = load(p)
    assert doc.format == "txt"
    assert "Требования к системе" in doc.text


def test_too_short(tmp_path):
    p = tmp_path / "s.md"
    p.write_text("# Заголовок\n\nКороткий текст.", encoding="utf-8")
    assert _code(p) == DiagnosticCode.TOO_SHORT


def test_not_found(tmp_path):
    assert _code(tmp_path / "missing.pdf") == DiagnosticCode.NOT_FOUND


def test_crlf_normalized(tmp_path):
    p = tmp_path / "crlf.md"
    p.write_bytes(LONG_RU.replace(". ", ".\r\n").encode("utf-8"))
    assert "\r" not in load(p).text
