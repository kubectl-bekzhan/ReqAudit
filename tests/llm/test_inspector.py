import re
from pathlib import Path

import pytest
from dotenv import load_dotenv

from reqaudit.ingest import load
from reqaudit.llm.client import LLM, LLMFailure
from reqaudit.llm.inspector import inspect
from reqaudit.llm.schemas import FindingOut, InspectOut, ReqReview, VerdictOut
from reqaudit.models import Criterion, Location, ReqType, Requirement, Severity, Source, VerdictStatus

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "requirements.md"


def _req(i: int, section: str) -> Requirement:
    loc = Location(section_path=["Док", section], line_start=i, line_end=i, char_start=i * 10, char_end=i * 10 + 5)
    return Requirement(rid=f"R-{i:02d}", doc_id=None, type=ReqType.FUNCTIONAL, quote=f"требование {i}",
                       summary=f"s{i}", block_ids=[f"B-{i:03d}"], location=loc)


def _rids(task: str) -> list[str]:
    return re.findall(r"^\[(R-\d+)\]", task, flags=re.M)


def _respond(task: str, stage: str):
    items = [ReqReview(rid=rid,
                       verdicts=[VerdictOut(criterion=Criterion.SINGULAR, status=VerdictStatus.OK)],
                       findings=[FindingOut(criterion=Criterion.UNAMBIGUOUS, severity=Severity.MINOR,
                                            quote=f"цитата {rid}", explanation="e", question="q", suggestion=None)])
             for rid in _rids(task)]
    items.append(ReqReview(rid="R-99", verdicts=[], findings=[
        FindingOut(criterion=Criterion.CORRECT, severity=Severity.MAJOR, quote="x", explanation="e", question="q",
                   suggestion=None)]))
    return InspectOut(items=items)


def _doc():
    return load(EXAMPLE)


async def test_grouping_by_section_max_five(fake_llm_factory):
    reqs = [_req(i, "A") for i in range(1, 8)] + [_req(i, "B") for i in range(8, 13)]
    llm = fake_llm_factory({"InspectOut": _respond})
    await inspect(_doc(), reqs, llm)
    groups = [_rids(c["task"]) for c in llm.calls]
    assert [len(g) for g in groups] == [5, 2, 5]
    assert all(c["stage"] == "inspector" for c in llm.calls)


async def test_unknown_rid_dropped_and_sources(fake_llm_factory):
    reqs = [_req(i, "A") for i in range(1, 4)]
    verdicts, findings, failed = await inspect(_doc(), reqs, fake_llm_factory({"InspectOut": _respond}))
    assert {f.rids[0] for f in findings} == {"R-01", "R-02", "R-03"}
    assert all(f.sources == [Source.INSPECTOR] for f in findings)
    assert len(verdicts) == 3 and not failed


async def test_failed_group_reported(fake_llm_factory):
    reqs = [_req(i, "A") for i in range(1, 7)]
    calls = {"n": 0}

    def flaky(task, stage):
        calls["n"] += 1
        return LLMFailure("inspector", "boom") if calls["n"] == 2 else _respond(task, stage)

    _, findings, failed = await inspect(_doc(), reqs, fake_llm_factory({"InspectOut": flaky}))
    assert failed == ["R-06"]
    assert len(findings) == 5


async def test_all_groups_failed_raises(fake_llm_factory):
    reqs = [_req(1, "A")]
    with pytest.raises(LLMFailure):
        await inspect(_doc(), reqs, fake_llm_factory({"InspectOut": lambda t, s: LLMFailure("inspector", "x")}))


@pytest.mark.live
async def test_inspector_flags_multi_statement_requirement():
    load_dotenv()
    doc = _doc()
    block = next(b for b in doc.blocks if b.text.startswith("**Ф-2.**"))
    req = Requirement(rid="R-01", doc_id="Ф-2", type=ReqType.FUNCTIONAL, quote=block.text, summary="месяц и состав расходов",
                      block_ids=[block.id], location=block.location)
    verdicts, findings, _ = await inspect(doc, [req], LLM("dev"))
    singular = [v for v in verdicts if v.criterion == Criterion.SINGULAR]
    assert singular and singular[0].status == VerdictStatus.VIOLATION
    assert findings


async def test_at_most_three_findings_per_requirement_keeping_most_severe(fake_llm_factory):
    sev = [Severity.MINOR, Severity.CRITICAL, Severity.MINOR, Severity.MAJOR, Severity.MINOR]

    def many(task, stage):
        return InspectOut(items=[ReqReview(rid="R-01", verdicts=[], findings=[
            FindingOut(criterion=Criterion.UNAMBIGUOUS, severity=s, quote=f"q{i}", explanation="e", question="q",
                       suggestion=None) for i, s in enumerate(sev)])])

    _, findings, _ = await inspect(_doc(), [_req(1, "A")], fake_llm_factory({"InspectOut": many}))
    assert [f.severity for f in findings] == [Severity.CRITICAL, Severity.MAJOR, Severity.MINOR]


def test_inspector_prompt_limits_noise():
    from reqaudit.llm import prompts
    text = prompts.load("inspector")
    assert "не более 3" in text and "критериев приёмки" in text
