import re
from pathlib import Path
from types import SimpleNamespace

from reqaudit import pipeline
from reqaudit.llm.client import LLM, LLMFailure
from reqaudit.llm.schemas import (ChecklistOut, ClassifyItem, ClassifyOut, CriticOut, FindingOut, InspectOut,
                                  ReqReview, SetFindingOut, SetFindingsOut, TraceOut, VerdictOut)
from reqaudit.models import Criterion, ReadinessVerdict, ReqType, Severity, VerdictStatus

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "requirements.md"
SCAN = ROOT / "tests" / "fixtures" / "scan.pdf"
REAL_QUOTE = "Сервис передаёт push на отправку в течение минуты"


def _classify(task, stage):
    return ClassifyOut(items=[ClassifyItem(idx=int(i), kind="requirement", type=ReqType.FUNCTIONAL, summary="суть")
                              for i in re.findall(r"^\[(\d+)\]", task, flags=re.M)])


def _inspect(task, stage):
    return InspectOut(items=[ReqReview(rid=rid, verdicts=[VerdictOut(criterion=Criterion.VERIFIABLE,
                                                                     status=VerdictStatus.VIOLATION)],
                                       findings=[FindingOut(criterion=Criterion.VERIFIABLE, severity=Severity.MAJOR,
                                                            quote=REAL_QUOTE, explanation="e", question="q",
                                                            suggestion=None)])
                             for rid in re.findall(r"^\[(R-\d+)\]", task, flags=re.M)])


SET = SetFindingsOut(findings=[SetFindingOut(criterion=Criterion.SET_CONSISTENT, severity=Severity.CRITICAL,
                                             quote="Февральский счётчик вырос на 4 000 ₸", explanation="e",
                                             question="q", suggestion=None, rids=[], quote_b=None)])
FULL = {"ClassifyOut": _classify, "InspectOut": _inspect, "SetFindingsOut": SET,
        "TraceOut": TraceOut(rows=[], findings=[], proposed_ac=[]), "ChecklistOut": ChecklistOut(items=[]),
        "CriticOut": CriticOut(items=[])}


async def _run(llm, **kw):
    args = dict(profile="dev", runs=1, ocr=True, max_cost=None)
    args.update(kw)
    return await pipeline.run(EXAMPLE if "path" not in kw else args.pop("path"), llm=llm, **args)


async def test_full_run(fake_llm_factory):
    r = await _run(fake_llm_factory(FULL))
    assert r.requirements and r.findings and r.readiness == ReadinessVerdict.NOT_READY
    assert r.meta.partial_reason is None
    assert any(f.rule_id for f in r.findings)
    assert all(f.location for f in r.findings)


async def test_set_failure_gives_partial_report(fake_llm_factory):
    resp = dict(FULL)
    for k in ("SetFindingsOut", "TraceOut", "ChecklistOut"):
        resp[k] = lambda t, s: LLMFailure("set", "boom")
    r = await _run(fake_llm_factory(resp))
    assert r.meta.partial_reason and "набор" in r.meta.partial_reason
    assert any(f.rule_id for f in r.findings)


async def test_budget_zero_keeps_rules_only():
    class Msgs:
        async def parse(self, output_format, **kw):
            task = kw["messages"][0]["content"][1]["text"]
            parsed = FULL[output_format.__name__]
            parsed = parsed(task, "x") if callable(parsed) else parsed
            usage = SimpleNamespace(input_tokens=10, output_tokens=10, cache_read_input_tokens=0,
                                    cache_creation_input_tokens=0)
            return SimpleNamespace(stop_reason="end_turn", usage=usage, parsed_output=parsed)

    llm = LLM("dev", max_cost=0.0, client=SimpleNamespace(beta=SimpleNamespace(messages=Msgs())))
    r = await _run(llm, max_cost=0.0)
    assert r.meta.partial_reason and "лимит" in r.meta.partial_reason
    assert r.findings and all(f.rule_id for f in r.findings)


async def test_three_runs_call_inspector_three_times(fake_llm_factory):
    llm = fake_llm_factory(FULL)
    r = await _run(llm, runs=3)
    groups = sum(1 for c in llm.calls if c["stage"] == "inspector") // 3
    assert groups >= 1 and sum(1 for c in llm.calls if c["stage"] == "inspector") == 3 * groups
    assert r.meta.runs == 3


async def test_scan_goes_through_ocr(fake_llm_factory):
    resp = dict(FULL)
    resp["text"] = lambda content, stage: EXAMPLE.read_text(encoding="utf-8")
    r = await _run(fake_llm_factory(resp), path=SCAN)
    assert r.meta.ocr_used and r.requirements and r.diagnostic is None


async def test_scan_without_ocr_is_diagnostic(fake_llm_factory):
    r = await _run(fake_llm_factory(FULL), path=SCAN, ocr=False)
    assert r.diagnostic and r.diagnostic.code == "no_text"


async def test_all_llm_stages_failing_never_says_ready(fake_llm_factory):
    from reqaudit.models import Severity
    r = await _run(fake_llm_factory({}))
    assert r.meta.partial_reason
    assert r.readiness != ReadinessVerdict.READY
    if not any(f.severity == Severity.CRITICAL for f in r.findings):
        assert r.readiness == ReadinessVerdict.INCOMPLETE


async def test_large_scan_is_ocred_in_page_chunks(fake_llm_factory, tmp_path):
    import pymupdf
    from reqaudit.ingest.ocr import ocr_pdf
    doc = pymupdf.open()
    for _ in range(25):
        doc.new_page()
    calls = []
    llm = fake_llm_factory({"text": lambda content, stage: calls.append(1) or "текст страницы"})
    text = await ocr_pdf(llm, doc.tobytes())
    assert len(calls) == 3 and text.count("текст страницы") == 3


async def test_answers_reach_llm_stages_and_are_assessed(fake_llm_factory, tmp_path):
    from reqaudit.llm.schemas import AnswerAssessOut, AnswersOut
    q = tmp_path / "q.md"
    q.write_text("## F-001 · критичный · x\n\n> На карту приходится максимум один такой push за календарный месяц\n\n"
                 "Вопрос: Разрешён ли второй push после смены порога?\n\nОтвет: Да, разрешён.\n", encoding="utf-8")
    resp = dict(FULL)
    resp["AnswersOut"] = AnswersOut(items=[AnswerAssessOut(idx=1, status="closed",
                                                           revised_requirement="Не более одного push в месяц до смены порога.",
                                                           new_question=None)])
    llm = fake_llm_factory(resp)
    r = await _run(llm, answers_path=q)
    insp = [c for c in llm.calls if c["stage"] == "inspector"]
    assert insp and all("Уточнения автора" in c["document"] for c in insp)
    assert len(r.answers) == 1 and r.answers[0].status == "closed" and r.answers[0].location is not None
    assert r.answers[0].revised_requirement.startswith("Не более одного")


async def test_progress_callback_reports_stages(fake_llm_factory):
    seen = []
    await _run(fake_llm_factory(FULL), progress=seen.append)
    joined = " | ".join(seen)
    for stage in ("Загрузка", "Нарезка", "Правила", "Проверка требований", "Критик", "Готово"):
        assert stage in joined, (stage, seen)


async def test_effort_is_recorded_in_meta(fake_llm_factory):
    r = await _run(fake_llm_factory(FULL), effort="low")
    assert r.meta.effort == "low"


async def test_grouping_runs_and_fids_are_dense(fake_llm_factory):
    from reqaudit.llm.schemas import GroupOut
    resp = dict(FULL)
    resp["GroupOut"] = GroupOut(groups=[])
    llm = fake_llm_factory(resp)
    r = await _run(llm)
    assert any(c["stage"] == "group" for c in llm.calls)
    assert [f.fid for f in r.findings] == [f"F-{i:03d}" for i in range(1, len(r.findings) + 1)]
    assert all(f.fid == "" for f in r.dropped)


async def test_scan_without_key_says_key_is_needed(fake_llm_factory, monkeypatch):
    async def no_key(llm, data):
        raise LLMFailure("ocr", "не найден ключ API (ANTHROPIC_API_KEY): модель недоступна")
    monkeypatch.setattr("reqaudit.pipeline.ocr_pdf", no_key)
    r = await _run(fake_llm_factory(FULL), path=SCAN)
    assert r.diagnostic and "ключ" in r.diagnostic.hint and "Повторите позже" not in r.diagnostic.hint
