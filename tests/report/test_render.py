from datetime import datetime, timezone
from pathlib import Path

from reqaudit.models import (AuditResult, ChecklistItem, Criterion, CriterionVerdict, Diagnostic, DiagnosticCode,
                             Finding, Location, ProposedAC, ReadinessVerdict, ReqType, Requirement, RunMeta,
                             Severity, Source, TraceRow, VerdictStatus)
from reqaudit.report.render import render_markdown, resolve_format, write
from reqaudit.report.verdict import decide

HEADERS = ["## Кратко", "## 1. Паспорт прогона", "## 2. Нарезка требований", "## 3. Проверка каждого требования",
           "## 4. Проверка набора требований", "## 5. Чек-лист ревью", "## 6. Сводка",
           "## 7. Уточняющие вопросы автору", "## 8. Итог", "## Приложение А. Незначительные замечания",
           "## Приложение Б. Методика", "## Приложение В. Отброшенные находки",
           "## Приложение Г. Технические данные прогона"]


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
    assert top[0].startswith("F-001") and len(top) == 3
    assert "объяснение F-002" in top[1] and "Новая формулировка" in top[1]  # names the problem, then the fix
    assert decide([f for f in r.findings if f.severity != Severity.CRITICAL])[0] == ReadinessVerdict.READY_WITH_REMARKS
    assert decide([r.findings[2]])[0] == ReadinessVerdict.READY


def test_markdown_has_all_sections_in_order_and_quotes():
    md = render_markdown(_result())
    positions = [md.index(h) for h in HEADERS]
    assert positions == sorted(positions)
    assert "Не готов к разработке" in md
    for f in _result().findings:
        assert f.quote in md
    assert "| ID в отчёте | ID в документе | Раздел | Краткая формулировка | Цитата из документа |" in md
    row = next(line for line in md.splitlines() if line.startswith("| R-02 |"))
    assert "Месяц определяется по дате покупки" in row  # unnumbered requirement keeps its verbatim quote
    assert "### 4.3 Предлагаемые критерии приёмки" in md
    assert "цитата не найдена в документе" in md
    assert "Asia/Almaty" in md


def _section(md: str, start: str, end: str) -> str:
    return md[md.index(start):md.index(end)]


def test_passport_is_short_and_tech_data_in_appendix():
    md = render_markdown(_result())
    passport = _section(md, "## 1. Паспорт прогона", "## 2. Нарезка требований")
    assert passport.count("\n|") <= 7  # header + separator + 4-5 rows
    for must in ("requirements.md", "claude-opus-5-5", "v1.0"):
        assert must in passport
    assert "SHA-256" not in passport and "Токены" not in passport
    tech = md[md.index("## Приложение Г. Технические данные прогона"):]
    assert "SHA-256" in tech and "Стоимость" in tech


def test_minor_findings_only_in_appendix_and_questions_only_important():
    md = render_markdown(_result())
    body = _section(md, "## 3. Проверка каждого требования", "## 5. Чек-лист ревью")
    assert "**F-003 ·" not in body  # minor: no full card in the body
    appendix = _section(md, "## Приложение А. Незначительные замечания", "## Приложение Б. Методика")
    assert "F-003" in appendix and "Переводы и снятие наличных исключаются" in appendix
    questions = _section(md, "## 7. Уточняющие вопросы автору", "## 8. Итог")
    assert "вопрос F-002?" in questions and "вопрос F-003?" not in questions


def test_brief_block_has_verdict_and_top_defects():
    md = render_markdown(_result())
    brief = _section(md, "## Кратко", "## 1. Паспорт прогона")
    assert "Не готов к разработке" in brief and "F-001" in brief
    assert len(brief.splitlines()) <= 14


def test_major_findings_are_table_rows_critical_are_cards():
    md = render_markdown(_result())
    assert "**F-001 ·" in md          # critical: full card
    assert "**F-002 ·" not in md      # major: no card
    row = next(line for line in md.splitlines() if line.startswith("| F-002 |"))
    assert "Новая формулировка" in row and "объяснение F-002" in row


def test_compact_criteria_matrix():
    md = render_markdown(_result())
    assert "| ID | Нб | Ум | Од | Пл | Ед | Вп | Пр | Кр | Ст | Тр |" in md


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


def test_matrix_reconciled_with_findings():
    r = _result(verdicts=[CriterionVerdict(rid="R-01", criterion=Criterion.SINGULAR, status=VerdictStatus.VIOLATION),
                          CriterionVerdict(rid="R-01", criterion=Criterion.UNAMBIGUOUS, status=VerdictStatus.OK)])
    md = render_markdown(r)
    row = next(line for line in md.splitlines() if line.startswith("| R-01 |") and "✗" in line or line.startswith("| R-01 | ") and "?" in line)
    cells = [c.strip() for c in row.strip("|").split("|")][1:]
    order = ["necessary", "appropriate", "unambiguous", "complete", "singular"]
    assert cells[order.index("unambiguous")] == "✗"   # F-002 exists for R-01/unambiguous
    assert cells[order.index("singular")] == "?"      # model said violation, but no confirmed finding


def test_related_quote_rendered_in_card():
    f = _result().findings[0].model_copy(update={"related_quote": "Месяц определяется по дате совершения покупки"})
    md = render_markdown(_result(findings=[f] + _result().findings[1:]))
    assert "Противоречит:" in md and "Месяц определяется по дате совершения покупки" in md


def test_incomplete_verdict_label():
    r = _result(readiness=ReadinessVerdict.INCOMPLETE, findings=[], top_fixes=[])
    assert "Проверка неполная" in render_markdown(r)


def test_answers_section_and_brief_line():
    from reqaudit.models import AnswerOutcome
    a = AnswerOutcome(question="Разрешён ли второй push?", answer="Да.", quote="максимум один такой push",
                      status="closed", revised_requirement="Новый текст Ф-3", new_question=None)
    md = render_markdown(_result(answers=[a]))
    assert "## 9. Учёт ответов автора" in md and "Новый текст Ф-3" in md
    brief = md[md.index("## Кратко"):md.index("## 1. Паспорт прогона")]
    assert "Учтено ответов автора: 1" in brief
    assert md.index("## 8. Итог") < md.index("## 9. Учёт ответов автора") < md.index("## Приложение А")
    assert "## 9. Учёт ответов автора" not in render_markdown(_result())


def test_fintech_subsection():
    base = _result()
    fin = base.findings[1].model_copy(update={"fid": "F-010", "category": "fintech", "rids": [],
                                              "criterion": Criterion.SET_COMPLETE})
    md = render_markdown(_result(findings=base.findings + [fin]))
    sec = md[md.index("### 4.4 Финтех-риски"):md.index("## 5. Чек-лист ревью")]
    assert "F-010" in sec
    assert "Финтех-рисков не найдено" in render_markdown(_result())


def test_html_has_findings_explorer(tmp_path):
    from reqaudit.report.render import render_html
    html = render_html(_result())
    assert 'id="explorer"' in html and 'data-filter="critical"' in html and 'id="explorer-search"' in html
    for f in _result().findings:
        assert f'data-sev="{f.severity.value}"' in html and f.fid in html
    assert html.index('id="explorer"') < html.index("Паспорт прогона")
    assert "<script>" in html


def test_html_escapes_document_quotes():
    from reqaudit.report.render import render_html
    f = _result().findings[0].model_copy(update={"quote": "<script>alert(1)</script> текст"})
    html = render_html(_result(findings=[f]))
    explorer = html[html.index('id="explorer"'):html.index("Паспорт прогона")]
    assert "<script>alert(1)" not in explorer


def test_tech_appendix_shows_runs_and_effort():
    md = render_markdown(_result(meta=_result().meta.model_copy(update={"effort": "high"})))
    tech = md[md.index("## Приложение Г. Технические данные прогона"):]
    assert "| Прогонов LLM-этапов | 3 |" in tech and "| Effort модели | high |" in tech
    md2 = render_markdown(_result())
    assert "| Effort модели | по профилю |" in md2


def test_top_prefers_contradictions_and_brief_is_not_truncated():
    base = _result()
    long_expl = "Очень длинное объяснение " * 20
    contra = base.findings[1].model_copy(update={"fid": "F-005", "severity": Severity.CRITICAL,
                                                 "related_quote": "x", "related_location": base.findings[1].location,
                                                 "explanation": long_expl.strip()})
    v, top = decide([base.findings[0], contra])
    assert top[0].startswith("F-005")  # contradiction first among criticals
    md = render_markdown(_result(findings=[base.findings[0], contra]))
    brief = md[md.index("## Кратко"):md.index("## 1. Паспорт прогона")]
    assert long_expl.strip() in brief and "..." not in brief


def test_extra_places_rendered():
    f = _result().findings[0].model_copy(update={"extra_quotes": ["Ещё одна цитата"], "extra_locations": [_loc(5, 9)]})
    md = render_markdown(_result(findings=[f] + _result().findings[1:]))
    assert "Также в документе:" in md and "Ещё одна цитата" in md


def test_equal_contradictions_follow_document_order():
    base = _result().findings[1]
    early = base.model_copy(update={"fid": "F-001", "severity": Severity.CRITICAL, "related_location": base.location,
                                    "location": _loc(10, 20, line=40)})
    late = base.model_copy(update={"fid": "F-002", "severity": Severity.CRITICAL, "related_location": base.location,
                                   "extra_locations": [_loc(1, 2)] * 4, "location": _loc(900, 950, line=120)})
    from reqaudit.report.verdict import rank
    assert [f.fid for f in rank([late, early])] == ["F-001", "F-002"]


def test_requirements_with_violations_follow_the_matrix():
    base = _result()
    grouped = base.findings[0].model_copy(update={"rids": ["R-01", "R-02"]})  # set-level problem touching 2 reqs
    md = render_markdown(_result(findings=[grouped, base.findings[1]]))
    assert "| Требований с нарушениями | 1 |" in md  # only R-01 has a requirement-level finding (F-002)


def test_fintech_not_duplicated_and_missing_fix_is_explained():
    base = _result()
    fin = base.findings[1].model_copy(update={"fid": "F-010", "category": "fintech", "rids": [],
                                              "criterion": Criterion.SET_COMPLETE, "suggestion": None})
    md = render_markdown(_result(findings=base.findings + [fin]))
    assert md.count("| F-010 |") == 1
    assert "нужен ответ автора" in md


def test_diagnostic_passport_says_model_not_called():
    from reqaudit.models import Diagnostic, DiagnosticCode
    r = AuditResult(meta=_result().meta, diagnostic=Diagnostic(code=DiagnosticCode.CORRUPTED, message="m", hint="h"))
    assert "не вызывалась" in render_markdown(r)
