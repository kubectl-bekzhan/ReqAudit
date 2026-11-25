from pathlib import Path

from reqaudit.ingest import load
from reqaudit.ingest.text import build_document
from reqaudit.models import ReqType, Requirement
from reqaudit.rules import run_all
from reqaudit.segment.structure import candidates

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "requirements.md"
FILLER = "\n\nДополнительный контекст документа задаёт длину текста требований. " * 4


def _reqs(doc) -> list[Requirement]:
    return [Requirement(rid=f"R-{i:02d}", doc_id=c.doc_id, type=ReqType.FUNCTIONAL, quote=c.text, summary=c.text[:50],
                        block_ids=c.block_ids, location=c.location) for i, c in enumerate(candidates(doc), 1)]


def _run(tmp_path, body: str):
    text = "# Требования\n\n" + body + FILLER
    doc = build_document(tmp_path / "x.md", text.encode(), text, "md")
    return doc, run_all(doc, _reqs(doc))


def test_ambiguous_word(tmp_path):
    doc, fs = _run(tmp_path, "* Система должна быстро отвечать пользователю на запрос.")
    amb = [f for f in fs if f.rule_id == "AMB-WORD"]
    assert len(amb) == 1 and amb[0].quote == "быстро"
    assert doc.text[amb[0].location.char_start:amb[0].location.char_end] == "быстро"
    assert amb[0].rids == ["R-01"]


def test_ambiguous_word_respects_word_boundaries(tmp_path):
    _, fs = _run(tmp_path, "* Система выполняет быстрое сохранение. Прибыстром тексте нет слова.")
    assert [f.quote for f in fs if f.rule_id == "AMB-WORD"] == ["быстрое"]


def test_range_without_inclusivity(tmp_path):
    _, fs = _run(tmp_path, "* Пользователь вводит число от 1 до 10 в поле формы.")
    assert any(f.rule_id == "RNG-INCL" for f in fs)
    _, fs2 = _run(tmp_path, "* Пользователь вводит число от 1 до 10 включительно в поле формы.")
    assert not any(f.rule_id == "RNG-INCL" for f in fs2)


def test_example_document_rules():
    doc = load(EXAMPLE)
    fs = run_all(doc, _reqs(doc))
    ids = {f.rule_id for f in fs}
    assert {"API-GET-MUTATION", "API-ERROR-UNDER-2XX", "PH-EMPTY", "PH-CHECKBOX"} <= ids
    assert any(f.rule_id == "PH-EMPTY" and "заполняются" in f.quote for f in fs)
    assert all(f.location is not None for f in fs)
    assert all(f.sources == ["rule"] for f in fs)


def test_example_status_and_type_mismatch():
    doc = load(EXAMPLE)
    fs = run_all(doc, _reqs(doc))
    status = [f for f in fs if f.rule_id == "API-STATUS-MISMATCH"]
    codes = {c for f in status for c in ("201", "404") if f"Код ответа {c}" in f.explanation}
    assert codes == {"201", "404"}, [f.explanation for f in status]
    assert any(f.rule_id == "API-TYPE-MISMATCH" for f in fs)


def test_no_api_rules_without_api_section(tmp_path):
    _, fs = _run(tmp_path, "* Отчёт формируется раз в сутки и сохраняется в архив.")
    assert not any((f.rule_id or "").startswith("API-") for f in fs)


def test_signoff_location_covers_header():
    doc = load(EXAMPLE)
    f = next(f for f in run_all(doc, _reqs(doc)) if f.rule_id == "PH-SIGNOFF")
    assert "Подпись" in doc.text[f.location.char_start:f.location.char_end]


def test_placeholder_rule_ignores_ordinary_verbs(tmp_path):
    _, fs = _run(tmp_path, "* Клиент заполняет форму заявки и отправляет её.\n* Поле заполняется автоматически системой.")
    assert not any(f.rule_id == "PH-EMPTY" for f in fs)


def test_vague_word_next_to_number_is_not_flagged(tmp_path):
    _, fs = _run(tmp_path, "* Файл формируется за 5 секунд или быстрее после нажатия кнопки.")
    assert not any(f.rule_id == "AMB-WORD" for f in fs)
