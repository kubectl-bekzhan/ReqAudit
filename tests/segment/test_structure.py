from pathlib import Path

from reqaudit.ingest import load
from reqaudit.ingest.text import build_document
from reqaudit.segment.ids import find_doc_id
from reqaudit.segment.structure import candidates

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "requirements.md"
PDF = ROOT / "tests" / "fixtures" / "requirements.pdf"


def test_find_doc_id():
    assert find_doc_id("**Ф-2.** Месяц определяется по дате") == "Ф-2"
    assert find_doc_id("REQ-001 текст требования") == "REQ-001"
    assert find_doc_id("1.2.3 Система должна") == "1.2.3"
    assert find_doc_id("Просто текст") is None
    assert find_doc_id("B2B продажи растут") is None


def test_example_candidates_have_functional_ids():
    ids = {c.doc_id for c in candidates(load(EXAMPLE))}
    assert {"Ф-1", "Ф-2", "Ф-3", "Ф-4"} <= ids


def test_pdf_candidates_have_same_ids():
    ids = {c.doc_id for c in candidates(load(PDF))}
    assert {"Ф-1", "Ф-2", "Ф-3", "Ф-4"} <= ids


def test_document_without_ids(tmp_path):
    paras = [f"Система должна выполнять операцию номер {w} в течение рабочего дня без участия оператора."
             for w in ("один", "два", "три", "четыре", "пять")]
    text = "# Требования\n\n" + "\n\n".join(paras) + "\n"
    doc = build_document(tmp_path / "x.md", text.encode(), text, "md")
    cs = candidates(doc)
    assert len(cs) == 5
    assert all(c.doc_id is None for c in cs)
    assert cs[0].text == paras[0]


def test_headings_excluded_and_code_attached(tmp_path):
    text = ("# Раздел\n\nСистема должна строить схему взаимодействия компонентов.\n\n```text\nA → B → C\n```\n\n"
            + "Дополнительный абзац с описанием важного поведения системы при ошибке. " * 3 + "\n")
    doc = build_document(tmp_path / "x.md", text.encode(), text, "md")
    cs = candidates(doc)
    assert len(cs) == 2
    assert "A → B → C" in cs[0].text
    assert len(cs[0].block_ids) == 2
    assert all(not c.text.startswith("Раздел") for c in cs)
