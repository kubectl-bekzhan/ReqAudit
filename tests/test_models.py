from datetime import datetime, timezone

from reqaudit.models import (
    AuditResult,
    ChecklistItem,
    Criterion,
    CriterionVerdict,
    Finding,
    Location,
    ProposedAC,
    ReadinessVerdict,
    ReqType,
    Requirement,
    RunMeta,
    Severity,
    Source,
    TraceRow,
    Usage,
    VerdictStatus,
)


def _loc() -> Location:
    return Location(section_path=["A", "B"], line_start=3, line_end=3, char_start=10, char_end=40)


def test_audit_result_json_roundtrip():
    r = AuditResult(
        meta=RunMeta(
            doc_name="requirements.md",
            sha256="abc",
            started_at=datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc),
            agent_version="v0",
            profile="dev",
            runs=1,
            models={"inspector": "claude-haiku-5-5"},
            usage=[Usage(stage="inspector", model="claude-haiku-5-5", input_tokens=1, output_tokens=2,
                         cache_read_tokens=3, cache_write_tokens=4, cost_usd=0.001)],
        ),
        requirements=[Requirement(rid="R-01", doc_id="Ф-1", type=ReqType.FUNCTIONAL, quote="q",
                                  summary="s", block_ids=["B-001"], location=_loc())],
        verdicts=[CriterionVerdict(rid="R-01", criterion=Criterion.SINGULAR, status=VerdictStatus.VIOLATION)],
        findings=[Finding(fid="F-001", rids=["R-01"], criterion=Criterion.UNAMBIGUOUS, severity=Severity.MAJOR,
                          quote="q", explanation="e", question="?", sources=[Source.RULE, Source.INSPECTOR],
                          rule_id="AMB-WORD", location=_loc(), confidence=0.67)],
        checklist=[ChecklistItem(question="q", answer="Нет", justification="j")],
        traceability=[TraceRow(goal=None, rid="R-01", acceptance_rids=[])],
        proposed_ac=[ProposedAC(rid="R-01", given="g", when="w", then="t", rationale="r")],
        readiness=ReadinessVerdict.NOT_READY,
        top_fixes=["F-001: fix"],
    )
    assert AuditResult.model_validate_json(r.model_dump_json()) == r
