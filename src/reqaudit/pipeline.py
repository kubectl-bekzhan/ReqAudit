"""Pipeline orchestration: Ingest -> Segment -> Rules -> (Inspector || Set Analyzer) x runs -> Verify -> Critic -> Verdict."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from reqaudit import ingest, rules, segment
from reqaudit.llm import critic, inspector, set_analyzer
from reqaudit.llm.client import LLM
from reqaudit.models import AuditResult, IngestError, RunMeta
from reqaudit.report import verdict
from reqaudit.verify import consensus, dedup, grounding
from reqaudit.version import agent_version


async def run(input_path: Path, *, profile: str, runs: int, ocr: bool, max_cost: float | None,
              trace_path: Path | None = None) -> AuditResult:
    llm = LLM(profile, max_cost=max_cost)
    llm.trace_path = trace_path
    meta = RunMeta(doc_name=input_path.name, sha256=None, started_at=datetime.now(timezone.utc),
                   agent_version=agent_version(), profile=profile, runs=runs, models=llm.models())
    try:
        doc = ingest.load(input_path, ocr=None)
    except IngestError as e:
        meta.finished_at = datetime.now(timezone.utc)
        return AuditResult(meta=meta, diagnostic=e.diagnostic)

    meta.sha256, meta.doc_name, meta.ocr_used = doc.source_sha256, Path(doc.source_path).name, doc.ocr_used
    reqs = await segment.segment(doc, llm)
    rule_findings = rules.run_all(doc, reqs)

    runs_findings, verdicts, set_result = [], [], set_analyzer.SetAnalysis()
    for _ in range(runs):
        v, found = await inspector.inspect(doc, reqs, llm)
        s = await set_analyzer.analyze(doc, reqs, llm)
        kept, _dropped = grounding.ground(doc, found + s.findings)
        runs_findings.append(kept)
        verdicts, set_result = verdicts or v, set_result if set_result.findings else s

    llm_findings, unstable = consensus.annotate(runs_findings)
    merged = dedup.merge(rule_findings + llm_findings)
    findings, dropped = await critic.review(doc, merged, llm)
    dropped = unstable + dropped
    readiness, top = verdict.decide(findings)

    meta.finished_at, meta.usage, meta.models = datetime.now(timezone.utc), llm.usage, llm.models()
    return AuditResult(meta=meta, requirements=reqs, verdicts=verdicts, findings=findings, dropped=dropped,
                       checklist=set_result.checklist, traceability=set_result.traceability,
                       proposed_ac=set_result.proposed_ac, readiness=readiness, top_fixes=top)
