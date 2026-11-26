from pathlib import Path

from reqaudit.ingest import load
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.grouping import group
from reqaudit.llm.schemas import GroupOut, ProblemGroup
from reqaudit.models import Criterion, Finding, Severity, Source
from reqaudit.verify.grounding import locate

DOC = load(Path(__file__).resolve().parents[2] / "examples" / "requirements.md")
Q = ['{"result":"ERROR","message":"Проверьте сумму"}', "Ответ в случае, если параметры запроса заполнены неверно",
     "При отклонении суммы вернуть прежнее состояние и результат ERROR", "По умолчанию уведомление выключено"]


def _f(i, q, sev=Severity.MAJOR, rule=None):
    return Finding(fid=f"F-{i:03d}", rids=[f"R-{i:02d}"], criterion=Criterion.SET_CONSISTENT, severity=sev, quote=q,
                   explanation=f"e{i}", question=f"q{i}?", suggestion=f"s{i}", rule_id=rule,
                   sources=[Source.RULE] if rule else [Source.INSPECTOR], location=locate(DOC, q))


FINDINGS = [_f(1, Q[0], Severity.CRITICAL), _f(2, Q[1]), _f(3, Q[2], rule="API-X"), _f(4, Q[3], Severity.MINOR)]
RESP = {"GroupOut": GroupOut(groups=[ProblemGroup(fids=["F-001", "F-002", "F-003"],
                                                 explanation="Ошибка суммы описана и как 200, и как 400.",
                                                 question="Какой код вернуть при неверной сумме: 400 или 200?",
                                                 suggestion="Вариант A: 400 и тело с message. Вариант B: 200 с result=ERROR.")])}


async def test_group_merges_one_problem_into_one_finding(fake_llm_factory):
    out = await group(DOC, FINDINGS, fake_llm_factory(RESP))
    assert len(out) == 2
    merged = next(f for f in out if f.extra_quotes)
    assert merged.severity == Severity.CRITICAL and len(merged.extra_quotes) == 2 and len(merged.extra_locations) == 2
    assert merged.question.startswith("Какой код") and merged.suggestion.startswith("Вариант A")
    assert set(merged.rids) == {"R-01", "R-02", "R-03"} and merged.rule_id == "API-X"
    assert Source.RULE in merged.sources


async def test_group_failure_keeps_findings(fake_llm_factory):
    out = await group(DOC, FINDINGS, fake_llm_factory({"GroupOut": lambda t, s: LLMFailure("group", "x")}))
    assert out == FINDINGS


async def test_unknown_or_single_fids_are_ignored(fake_llm_factory):
    resp = {"GroupOut": GroupOut(groups=[ProblemGroup(fids=["F-001"], explanation="x", question="y", suggestion=None),
                                         ProblemGroup(fids=["F-404", "F-002"], explanation="x", question="y",
                                                      suggestion=None)])}
    assert len(await group(DOC, FINDINGS, fake_llm_factory(resp))) == 4
