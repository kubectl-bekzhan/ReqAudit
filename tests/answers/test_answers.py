from pathlib import Path

from reqaudit.answers import parse_answers, render_notes, write_questions
from reqaudit.ingest import load
from reqaudit.models import Criterion, Finding, Severity, Source
from reqaudit.verify.grounding import locate

ROOT = Path(__file__).resolve().parents[2]
DOC = load(ROOT / "examples" / "requirements.md")
Q3 = "На карту приходится максимум один такой push за календарный месяц"


def _f(fid, sev, quote):
    return Finding(fid=fid, criterion=Criterion.SET_CONSISTENT, severity=sev, quote=quote, explanation="e",
                   question=f"Вопрос про {fid}?", sources=[Source.SET_ANALYZER], location=locate(DOC, quote))


def _result(findings):
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "report"))
    from test_render import _result as base
    return base(findings=findings)


def test_questions_file_has_only_important_findings(tmp_path):
    r = _result([_f("F-001", Severity.CRITICAL, Q3), _f("F-002", Severity.MINOR, "По умолчанию уведомление выключено")])
    p = tmp_path / "r.questions.md"
    write_questions(r, p)
    text = p.read_text(encoding="utf-8")
    assert "## F-001 · критичный" in text and "Вопрос: Вопрос про F-001?" in text and "Ответ:" in text
    assert "F-002" not in text
    assert Q3 in text


def test_parse_only_answered_items(tmp_path):
    r = _result([_f("F-001", Severity.CRITICAL, Q3),
                 _f("F-002", Severity.MAJOR, "Сервис передаёт push на отправку в течение минуты")])
    p = tmp_path / "q.md"
    write_questions(r, p)
    text = p.read_text(encoding="utf-8").replace("Ответ:\n", "Ответ: Да, после смены порога второй push разрешён.\n", 1)
    p.write_text(text, encoding="utf-8")
    answers = parse_answers(p)
    assert len(answers) == 1
    a = answers[0]
    assert a.quote == Q3 and a.answer == "Да, после смены порога второй push разрешён." and a.question.endswith("?")


def test_multiline_answer_and_notes(tmp_path):
    p = tmp_path / "q.md"
    p.write_text(f"# Вопросы\n\n## F-007 · существенный · где-то\n\n> {Q3}\n\nВопрос: Что?\n\nОтвет: Строка 1.\nСтрока 2.\n\n"
                 "## F-008 · существенный · там\n\n> цитата\n\nВопрос: А это?\n\nОтвет:\n", encoding="utf-8")
    answers = parse_answers(p)
    assert len(answers) == 1 and answers[0].answer == "Строка 1. Строка 2."
    notes = render_notes(answers)
    assert "Уточнения автора" in notes and "Строка 1. Строка 2." in notes and Q3 in notes
