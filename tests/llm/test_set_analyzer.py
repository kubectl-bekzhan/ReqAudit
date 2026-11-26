from pathlib import Path

import pytest
from dotenv import load_dotenv

from reqaudit.ingest import load
from reqaudit.llm.client import LLM, LLMFailure
from reqaudit.llm.schemas import ChecklistItemOut, ChecklistOut, SetFindingOut, SetFindingsOut, TraceOut
from reqaudit.llm.set_analyzer import analyze
from reqaudit.models import Criterion, ProposedAC, ReqType, Requirement, Severity, Source, TraceRow
from reqaudit.segment.structure import candidates

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "requirements.md"
DOC = load(EXAMPLE)


def _reqs():
    return [Requirement(rid=f"R-{i:02d}", doc_id=c.doc_id, type=ReqType.FUNCTIONAL, quote=c.text, summary=c.text[:60],
                        block_ids=c.block_ids, location=c.location) for i, c in enumerate(candidates(DOC), 1)]


def _sf(quote, quote_b=None):
    return SetFindingOut(criterion=Criterion.SET_CONSISTENT, severity=Severity.CRITICAL, quote=quote,
                         explanation="e", question="q", suggestion=None, rids=["R-01"], quote_b=quote_b)


RESP = {
    "SetFindingsOut": lambda t, s: SetFindingsOut(findings=[_sf("Февральский счётчик вырос на 4 000 ₸",
                                                                "Месяц определяется по дате совершения покупки")]),
    "TraceOut": TraceOut(rows=[TraceRow(goal="цель", rid="R-01", acceptance_rids=[])], findings=[],
                         proposed_ac=[ProposedAC(rid="R-01", given="g", when="w", then="t", rationale="r")]),
    "ChecklistOut": ChecklistOut(items=[ChecklistItemOut(question="Требование может быть протестировано", answer="Нет",
                                                         justification="j", quote="заполняются тестировщиками")]),
}


async def test_four_passes_and_quote_b(fake_llm_factory):
    llm = fake_llm_factory(RESP)
    res = await analyze(DOC, _reqs(), llm)
    assert len(llm.calls) == 5 and {c["stage"] for c in llm.calls} == {"set"}
    assert len(res.findings) == 3  # consistency, completeness, fintech (side B is kept as related_quote)
    assert sum(1 for f in res.findings if f.category == "fintech") == 1
    assert all(f.sources == [Source.SET_ANALYZER] for f in res.findings)
    assert res.traceability[0].rid == "R-01" and res.proposed_ac[0].given == "g"
    assert res.checklist[0].location is not None and not res.failures


async def test_checklist_quote_not_found_is_cleared(fake_llm_factory):
    resp = dict(RESP)
    resp["ChecklistOut"] = ChecklistOut(items=[ChecklistItemOut(question="q", answer="Да", justification="j",
                                                                quote="текста такого нет нигде в документе")])
    res = await analyze(DOC, _reqs(), fake_llm_factory(resp))
    assert res.checklist[0].quote is None and res.checklist[0].location is None


async def test_one_failed_pass_does_not_break_others(fake_llm_factory):
    resp = dict(RESP)
    resp["TraceOut"] = lambda t, s: LLMFailure("set", "boom")
    res = await analyze(DOC, _reqs(), fake_llm_factory(resp))
    assert res.failures == ["traceability"]
    assert res.findings and res.checklist


@pytest.mark.live
async def test_set_finds_acceptance_vs_rule_conflict():
    load_dotenv()
    from reqaudit.verify.grounding import ground
    res = await analyze(DOC, _reqs(), LLM("dev"))
    kept, _ = ground(DOC, res.findings)
    target = DOC.text.index("31 января")
    assert any(f.location.char_start <= target + 20 and f.location.char_end >= target - 40 for f in kept)


async def test_contradiction_is_one_finding_with_related_quote(fake_llm_factory):
    res = await analyze(DOC, _reqs(), fake_llm_factory(RESP))
    with_related = [f for f in res.findings if f.related_quote]
    assert len(with_related) == 3  # one per SetFindingsOut pass, each with both sides
    assert with_related[0].related_quote == "Месяц определяется по дате совершения покупки"


def test_fintech_and_calibration_prompts():
    from reqaudit.llm import prompts
    fin = prompts.load("set_fintech").lower()
    for topic in ("персональн", "минимальных единицах", "часов", "идемпотентн", "аудит", "откат"):
        assert topic in fin, topic
    crit = prompts.load("criteria_ru")
    assert "Не завышай важность" in crit and "Примеры калибровки" in crit


def test_prompts_do_not_decide_for_the_author():
    from reqaudit.llm import prompts
    for name in ("inspector", "set_consistency", "set_completeness", "group"):
        assert "Вариант A" in prompts.load(name), name
    assert "проектное решение" in prompts.load("criteria_ru")
