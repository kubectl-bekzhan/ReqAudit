"""Problem grouping: findings that describe one problem become one finding with all its places, one question, one fix."""
from __future__ import annotations

from reqaudit.llm import prompts
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.schemas import GroupOut
from reqaudit.models import Document, Finding, Source
from reqaudit.report import labels
from reqaudit.verify.dedup import SEVERITY_RANK

MAX_FINDINGS = 150


def _task(findings: list[Finding]) -> str:
    lines = ["Находки:"]
    for f in findings:
        where = " › ".join(f.location.section_path[-2:]) if f.location else "—"
        lines.append(f"[{f.fid}] {f.severity.value} · {labels.CRITERION[f.criterion]} · {where}\n"
                     f"Цитата: {f.quote}\nСуть: {f.explanation}\nВопрос: {f.question}\nИсправление: {f.suggestion or '—'}\n")
    return "\n".join(lines)


async def group(doc: Document, findings: list[Finding], llm, *, notes: str = "") -> list[Finding]:
    if len(findings) < 2:
        return findings
    try:
        res = await llm.structured("group", system=prompts.load("group"), document=doc.text + notes,
                                   task=_task(findings[:MAX_FINDINGS]), schema=GroupOut)
    except LLMFailure:
        return findings
    by_fid = {f.fid: f for f in findings}
    used: set[str] = set()
    merged: list[Finding] = []
    for g in res.groups:
        members = [by_fid[x] for x in dict.fromkeys(g.fids) if x in by_fid and x not in used]
        if len(members) < 2:
            continue
        used.update(m.fid for m in members)
        members.sort(key=lambda f: (SEVERITY_RANK[f.severity], -(f.related_location is not None)))
        head, rest = members[0], members[1:]
        extra = [(m.quote, m.location) for m in rest if m.location is not None]
        merged.append(head.model_copy(update={
            "explanation": g.explanation or head.explanation,
            "question": g.question or head.question,
            "suggestion": g.suggestion if g.suggestion is not None else head.suggestion,
            "rids": list(dict.fromkeys(r for m in members for r in m.rids)),
            "sources": list(dict.fromkeys(s for m in members for s in m.sources)),
            "rule_id": next((m.rule_id for m in members if m.rule_id), None),
            "category": next((m.category for m in members if m.category), None),
            "extra_quotes": [q for q, _ in extra],
            "extra_locations": [loc for _, loc in extra],
            "confidence": max(m.confidence for m in members),
        }))
    return merged + [f for f in findings if f.fid not in used]
