from pathlib import Path

from reqaudit.ingest import load
from reqaudit.models import Criterion, Finding, Severity, Source
from reqaudit.verify.grounding import ground, locate
from reqaudit.verify.normalize import norm, norm_with_map

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = load(ROOT / "examples" / "requirements.md")
PDF = load(ROOT / "tests" / "fixtures" / "requirements.pdf")


def _f(quote: str) -> Finding:
    return Finding(criterion=Criterion.UNAMBIGUOUS, severity=Severity.MAJOR, quote=quote, explanation="e",
                   question="q", sources=[Source.INSPECTOR])


def test_norm_rules():
    assert norm("**Ф-1.**  Ёлка «тест» — A|B<br>C") == "ф-1.елка\"тест\"-abc"
    s, m = norm_with_map("a **b** c")
    assert s == "abc" and [("a **b** c")[i] for i in m] == ["a", "b", "c"]


def test_locate_strips_markdown():
    loc = locate(EXAMPLE, "Ф-1. Держатель активной карты KZT")
    assert loc is not None
    line = EXAMPLE.text.splitlines()[loc.line_start - 1]
    assert "**Ф-1.**" in line
    assert loc.section_path[-1] == "Функциональные требования"


def test_locate_with_guillemets_and_linebreak():
    loc = locate(EXAMPLE, "Приложение читает и сохраняет настройки через дочерний документ\n«Уведомление о расходах по карте — REST API»")
    assert loc is not None and loc.section_path[-1] == "Требования к интеграции"


def test_locate_fabricated_quote_is_none():
    assert locate(EXAMPLE, "Сервис хранит данные в блокчейне") is None


def test_locate_in_pdf_despite_spacing():
    loc = locate(PDF, "Итог 50 000 ₸ и один push")
    assert loc is not None and loc.page is not None


def test_distinct_quotes_on_one_line_do_not_overlap():
    a = locate(EXAMPLE, "Переводы и снятие наличных исключаются")
    b = locate(EXAMPLE, "Возврат уменьшает расходы месяца исходной покупки")
    assert a and b and a.line_start == b.line_start
    assert a.char_end <= b.char_start or b.char_end <= a.char_start
    assert EXAMPLE.text[a.char_start:a.char_end] == "Переводы и снятие наличных исключаются"


def test_ground_splits_real_and_fabricated():
    kept, dropped = ground(EXAMPLE, [_f("Сервис передаёт push на отправку в течение минуты"),
                                     _f("По умолчанию уведомление выключено"),
                                     _f("Система использует квантовое шифрование")])
    assert len(kept) == 2 and all(f.location for f in kept)
    assert len(dropped) == 1 and dropped[0].dropped_reason == "цитата не найдена в документе"


def test_ground_rejects_too_short_quote():
    _, dropped = ground(EXAMPLE, [_f("push")])
    assert dropped[0].dropped_reason == "слишком короткая цитата"


def test_meaning_changed_quotes_are_rejected():
    for fake in ("По умолчанию уведомление включено.", "Переводы и снятие наличных включаются.",
                 "задаёт целый порог от 2 000 до 1 000 000 ₸ включительно"):
        assert locate(EXAMPLE, fake) is None, fake


def test_fuzzy_match_replaces_quote_with_document_text():
    kept, _ = ground(EXAMPLE, [_f("Сервис передаёт push на отправку в течении минуты после получения события")])
    assert kept and "в течение минуты" in kept[0].quote


def test_related_quote_is_grounded():
    f = _f("Февральский счётчик вырос на 4 000 ₸").model_copy(
        update={"related_quote": "Месяц определяется по дате совершения покупки в Алматы"})
    kept, _ = ground(EXAMPLE, [f])
    assert kept[0].related_location is not None
