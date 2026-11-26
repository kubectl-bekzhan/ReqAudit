from pathlib import Path

from reqaudit.fix import apply_fixes, plan_fixes
from reqaudit.ingest import load
from reqaudit.models import AnswerOutcome, Criterion, Finding, ReqType, Requirement, Severity, Source
from reqaudit.segment.structure import candidates
from reqaudit.verify.grounding import locate

DOC = load(Path(__file__).resolve().parents[1] / "examples" / "requirements.md")


def _reqs():
    return [Requirement(rid=f"R-{i:02d}", doc_id=c.doc_id, type=ReqType.FUNCTIONAL, quote=c.text, summary="s",
                        block_ids=c.block_ids, location=c.location) for i, c in enumerate(candidates(DOC), 1)]


REQS = _reqs()
F2 = next(r for r in REQS if r.doc_id == "Ф-2")
F3 = next(r for r in REQS if r.doc_id == "Ф-3")
AC_ROW = next(r for r in REQS if "48 500" in r.quote)


def _f(req, sev, suggestion, fid="F-001"):
    return Finding(fid=fid, rids=[req.rid], criterion=Criterion.SINGULAR, severity=sev, quote=req.quote[:40],
                   explanation="e", question="q", suggestion=suggestion, sources=[Source.INSPECTOR], location=req.location)


def test_list_item_requirement_is_replaced_keeping_marker_and_id():
    plan = plan_fixes(DOC, REQS, [_f(F2, Severity.MAJOR, "Месяц определяется по дате совершения покупки по времени UTC+5. В расходы входят проведённые покупки. Возврат уменьшает расходы месяца исходной покупки. Переводы и снятие наличных исключаются.")], [])
    fixed = apply_fixes(DOC, plan, redline=False)
    assert "* **Ф-2.** Месяц определяется по дате совершения покупки по времени UTC+5. В расходы входят проведённые покупки. Возврат уменьшает расходы месяца исходной покупки. Переводы и снятие наличных исключаются." in fixed
    assert "по дате совершения покупки в Алматы" not in fixed
    red = apply_fixes(DOC, plan, redline=True)
    assert "~~" in red and "→ **Месяц определяется по дате совершения покупки по времени UTC+5. В расходы входят проведённые покупки. Возврат уменьшает расходы месяца исходной покупки. Переводы и снятие наличных исключаются.**" in red


def test_minor_and_suggestionless_findings_are_ignored():
    plan = plan_fixes(DOC, REQS, [_f(F2, Severity.MINOR, "x y z"), _f(F3, Severity.MAJOR, None, "F-002")], [])
    assert not plan.replacements


def test_answer_revision_has_priority_over_finding_suggestion():
    ans = AnswerOutcome(question="q", answer="a", quote="На карту приходится максимум один такой push",
                        status="closed", revised_requirement="Когда расходы переходят от суммы ниже порога к сумме, равной порогу или выше, клиент получает push. На карту приходится максимум один такой push за календарный месяц, по ответу автора — и после смены порога.",
                        location=locate(DOC, "На карту приходится максимум один такой push"))
    plan = plan_fixes(DOC, REQS, [_f(F3, Severity.CRITICAL, "Текст из находки.")], [ans])
    assert [r.new for r in plan.replacements] == ["**Ф-3.** Когда расходы переходят от суммы ниже порога к сумме, равной порогу или выше, клиент получает push. На карту приходится максимум один такой push за календарный месяц, по ответу автора — и после смены порога."]
    assert plan.replacements[0].source == "ответ автора"


def test_table_rows_are_not_replaced_automatically():
    plan = plan_fixes(DOC, REQS, [_f(AC_ROW, Severity.CRITICAL, "Новая строка критерия")], [])
    assert not plan.replacements and plan.skipped and plan.skipped[0].rid == AC_ROW.rid


def test_instruction_style_suggestions_are_not_spliced():
    F1 = next(r for r in REQS if r.doc_id == "Ф-1")
    for text in ("Добавить правило для смены статуса карты: уведомления не отправляются.",
                 "Дополнительно хранить накопленную сумму расходов.", "Укажите часовой пояс явно."):
        plan = plan_fixes(DOC, REQS, [_f(F1, Severity.CRITICAL, text)], [])
        assert not plan.replacements and plan.skipped, text


def test_multiline_blocks_are_not_replaced():
    multi = next(r for r in REQS if r.location.line_end > r.location.line_start and r.type)
    plan = plan_fixes(DOC, REQS, [_f(multi, Severity.CRITICAL, "Новый текст требования без указаний.")], [])
    assert not plan.replacements


def test_redline_carries_draft_warning():
    from reqaudit.fix import render_redline
    plan = plan_fixes(DOC, REQS, [_f(F2, Severity.MAJOR, "Месяц определяется по дате совершения покупки по времени UTC+5. В расходы входят проведённые покупки. Возврат уменьшает расходы месяца исходной покупки. Переводы и снятие наличных исключаются.")], [])
    red = render_redline(DOC, plan)
    assert "Черновик правок" in red and "повторн" in red


def test_partial_rewrite_that_drops_original_content_is_not_spliced():
    partial = "На карту приходится не более одного push за календарный месяц, в том числе после изменения порога."
    plan = plan_fixes(DOC, REQS, [_f(F3, Severity.CRITICAL, partial)], [])
    assert not plan.replacements and "часть исходного" in plan.skipped[0].reason
    full = ("Когда расходы переходят от суммы ниже порога к сумме, равной порогу или выше, клиент получает push. "
            "На карту приходится максимум один такой push за календарный месяц, в том числе после изменения порога.")
    assert plan_fixes(DOC, REQS, [_f(F3, Severity.CRITICAL, full)], []).replacements
