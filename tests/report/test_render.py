from datetime import datetime, timezone
from pathlib import Path

from reqaudit.models import (AuditResult, ChecklistItem, Criterion, CriterionVerdict, Diagnostic, DiagnosticCode,
                             Finding, Location, ProposedAC, ReadinessVerdict, ReqType, Requirement, RunMeta,
                             Severity, Source, TraceRow, VerdictStatus)
from reqaudit.report.render import render_markdown, resolve_format, write
from reqaudit.report.verdict import decide

HEADERS = ["## 1. Паспорт прогона", "## 2. Нарезка требований", "## 3. Проверка каждого требования",
           "## 4. Проверка набора требований", "## 5. Чек-лист ревью", "## 6. Сводка",
           "## 7. Уточняющие вопросы автору", "## 8. Итог", "## Приложение А. Методика",
           "## Приложение Б. Отброшенные находки"]


def _loc(a, b, line=3, page=None):
    return Location(section_path=["Часть A", "Функциональные требования"], line_start=line, line_end=line,
                    page=page, char_start=a, char_end=b)


def _finding(fid, sev, rids, quote, crit=Criterion.UNAMBIGUOUS, suggestion=None):
    return Finding(fid=fid, rids=rids, criterion=crit, severity=sev, quote=quote, explanation=f"объяснение {fid}",
                   question=f"вопрос {fid}?", suggestion=suggestion, sources=[Source.INSPECTOR], location=_loc(0, 5))


def _result(**over) -> AuditResult:
    meta = RunMeta(doc_name="requirements.md", sha256="ab" * 32, started_at=datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc),
                   finished_at=datetime(2026, 11, 25, 15, 2, tzinfo=timezone.utc), agent_version="v1.0",
                   profile="final", runs=3, models={"inspector": "claude-opus-5-5"})
    findings = [
        _finding("F-001", Severity.CRITICAL, [], "Февральский счётчик вырос на 4 000 ₸", Criterion.SET_CONSISTENT),
        _finding("F-002", Severity.MAJOR, ["R-01"], "задаёт целый порог от 1 000 до 1 000 000 ₸", suggestion="Новая формулировка"),
        _finding("F-003", Severity.MINOR, ["R-02"], "Переводы и снятие наличных исключаются", Criterion.COMPLETE),
    ]
    base = dict(
        meta=meta,
        requirements=[
            Requirement(rid="R-01", doc_id="Ф-1", type=ReqType.FUNCTIONAL, quote="**Ф-1.** Держатель карты задаёт порог",
                        summary="Клиент задаёт порог", block_ids=["B-010"], location=_loc(0, 30)),
            Requirement(rid="R-02", doc_id=None, type=ReqType.FUNCTIONAL, quote="Месяц определяется по дате покупки",
                        summary="Определение месяца", block_ids=["B-011"], location=_loc(31, 60, line=4)),
        ],
        verdicts=[CriterionVerdict(rid="R-01", criterion=Criterion.SINGULAR, status=VerdictStatus.OK)],
        findings=findings,
        dropped=[_finding("F-009", Severity.MINOR, [], "выдумка").model_copy(update={"dropped_reason": "цитата не найдена в документе"})],
        checklist=[ChecklistItem(question="Требование может быть протестировано", answer="Нет", justification="Нет критериев")],
        traceability=[TraceRow(goal="Дать клиенту возможность узнать о бюджете", rid="R-01", acceptance_rids=[])],
        proposed_ac=[ProposedAC(rid="R-01", given="порог 1 000 ₸", when="ввести 999", then="ошибка под полем", rationale="граница")],
        readiness=ReadinessVerdict.NOT_READY,
        top_fixes=["F-001: Согласовать критерий приёмки с Ф-2"],
    )
    base.update(over)
    return AuditResult(**base)


def test_decide_verdicts_and_top_fixes():
    r = _result()
    v, top = decide(r.findings)
    assert v == ReadinessVerdict.NOT_READY
    assert top[0].startswith("F-001:") and top[1] == "F-002: Новая формулировка" and len(top) == 3
    assert decide([f for f in r.findings if f.severity != Severity.CRITICAL])[0] == ReadinessVerdict.READY_WITH_REMARKS
    assert decide([r.findings[2]])[0] == ReadinessVerdict.READY


def test_markdown_has_all_sections_in_order_and_quotes():
    md = render_markdown(_result())
    positions = [md.index(h) for h in HEADERS]
    assert positions == sorted(positions)
    assert "Не готов к разработке" in md
    for f in _result().findings:
        assert f.quote in md
    assert "| ID в отчёте | ID в документе | Раздел | Краткая формулировка |" in md
    assert "### 4.4 Предлагаемые критерии приёмки" in md
    assert "цитата не найдена в документе" in md
    assert "Asia/Almaty" in md or "(Алматы)" in md


def test_diagnostic_report():
    r = AuditResult(meta=_result().meta, diagnostic=Diagnostic(code=DiagnosticCode.CORRUPTED, message="PDF повреждён",
                                                               hint="Пересохраните"))
    md = render_markdown(r)
    assert "## Диагностика входного файла" in md and "PDF повреждён" in md and "Проверка не выполнена" in md
    assert "Нарезка требований" not in md


def test_partial_banner():
    r = _result(meta=_result().meta.model_copy(update={"partial_reason": "этап set: ошибка API"}))
    assert "Отчёт неполный" in render_markdown(r)


def test_json_roundtrip(tmp_path):
    paths = write(_result(), tmp_path / "r.md", "md")
    assert {p.name for p in paths} == {"r.md", "r.json"}
    assert AuditResult.model_validate_json((tmp_path / "r.json").read_text(encoding="utf-8")) == _result()


def test_resolve_format():
    assert resolve_format(Path("r.html"), None, "pdf") == "html"
    assert resolve_format(Path("r"), None, "pdf") == "md"
    assert resolve_format(Path("r.md"), "same", "txt") == "md"
    assert resolve_format(Path("r.md"), "html", "md") == "html"


def test_html_output(tmp_path):
    paths = write(_result(), tmp_path / "r.html", "html")
    html = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert tmp_path / "r.html" in paths and "<table>" in html
    for h in HEADERS:
        assert h.removeprefix("## ") in html
