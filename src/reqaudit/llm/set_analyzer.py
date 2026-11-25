"""Set-level analysis: four focused passes run concurrently (consistency, completeness, traceability, checklist)."""
from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field

from reqaudit.llm import prompts
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.schemas import ChecklistOut, SetFindingOut, SetFindingsOut, TraceOut
from reqaudit.models import ChecklistItem, Document, Finding, ProposedAC, Requirement, Source, TraceRow
from reqaudit.verify.grounding import locate


class SetAnalysis(BaseModel):
    findings: list[Finding] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    traceability: list[TraceRow] = Field(default_factory=list)
    proposed_ac: list[ProposedAC] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)


PASSES = {
    "consistency": ("set_consistency", SetFindingsOut),
    "completeness": ("set_completeness", SetFindingsOut),
    "traceability": ("set_traceability", TraceOut),
    "checklist": ("set_checklist", ChecklistOut),
    "fintech": ("set_fintech", SetFindingsOut),
}


def _req_list(reqs: list[Requirement]) -> str:
    lines = ["Выделенные требования:"]
    for r in reqs:
        lines.append(f"[{r.rid}] {r.doc_id or '—'} ({r.type.value}; {' › '.join(r.location.section_path[-2:])}): {r.summary}")
    return "\n".join(lines)


def _to_findings(items: list[SetFindingOut], known: set[str], category: str | None = None) -> list[Finding]:
    out: list[Finding] = []
    for f in items:
        rids = [r for r in f.rids if r in known]
        base = dict(rids=rids, criterion=f.criterion, severity=f.severity, explanation=f.explanation,
                    question=f.question, suggestion=f.suggestion, sources=[Source.SET_ANALYZER], category=category)
        out.append(Finding(quote=f.quote, related_quote=f.quote_b or None, **base))
    return out


async def analyze(doc: Document, reqs: list[Requirement], llm, *, notes: str = "") -> SetAnalysis:
    task = _req_list(reqs)
    known = {r.rid for r in reqs}

    async def run(name: str):
        prompt, schema = PASSES[name]
        try:
            return await llm.structured("set", system=prompts.with_criteria(prompt), document=doc.text + notes, task=task,
                                        schema=schema)
        except LLMFailure as e:
            return e

    names = list(PASSES)
    results = dict(zip(names, await asyncio.gather(*(run(n) for n in names))))
    res = SetAnalysis(failures=[n for n, r in results.items() if isinstance(r, LLMFailure)])
    for name in ("consistency", "completeness", "fintech"):
        if not isinstance(results[name], LLMFailure):
            res.findings += _to_findings(results[name].findings, known, "fintech" if name == "fintech" else None)
    tr = results["traceability"]
    if not isinstance(tr, LLMFailure):
        res.traceability = [t for t in tr.rows if t.rid in known]
        res.findings += _to_findings(tr.findings, known)
        res.proposed_ac = [a for a in tr.proposed_ac if a.rid in known]
    cl = results["checklist"]
    if not isinstance(cl, LLMFailure):
        for it in cl.items:
            loc = locate(doc, it.quote) if it.quote else None
            res.checklist.append(ChecklistItem(question=it.question, answer=it.answer, justification=it.justification,
                                               quote=it.quote if loc else None, location=loc))
    return res
