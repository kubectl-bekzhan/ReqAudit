"""Per-requirement inspector: each requirement against the 10 requirement-level criteria."""
from __future__ import annotations

from reqaudit.llm import prompts
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.schemas import InspectOut
from reqaudit.models import CriterionVerdict, Document, Finding, Requirement, Source

GROUP = 5
MAX_PER_REQUIREMENT = 3
_RANK = {"critical": 0, "major": 1, "minor": 2}


def group_requirements(reqs: list[Requirement]) -> list[list[Requirement]]:
    groups: list[list[Requirement]] = []
    for r in reqs:
        key = tuple(r.location.section_path[-2:])
        last = groups[-1] if groups else None
        if last and len(last) < GROUP and tuple(last[-1].location.section_path[-2:]) == key:
            last.append(r)
        else:
            groups.append([r])
    return groups


def _task(group: list[Requirement]) -> str:
    lines = ["Проверь следующие требования:"]
    for r in group:
        meta = f"ID в документе: {r.doc_id or '—'}; раздел: {' › '.join(r.location.section_path[-2:]) or '—'}; тип: {r.type.value}"
        lines.append(f"[{r.rid}] ({meta})\n{r.quote}\n")
    return "\n".join(lines)


async def inspect(doc: Document, reqs: list[Requirement], llm, *, notes: str = "") -> tuple[list[CriterionVerdict], list[Finding], list[str]]:
    if not reqs:
        return [], [], []
    groups = group_requirements(reqs)
    results = await llm.structured_many("inspector", system=prompts.with_criteria("inspector"), document=doc.text + notes,
                                        tasks=[_task(g) for g in groups], schema=InspectOut)
    verdicts: list[CriterionVerdict] = []
    findings: list[Finding] = []
    failed: list[str] = []
    for group, res in zip(groups, results):
        if isinstance(res, LLMFailure):
            failed.extend(r.rid for r in group)
            continue
        wanted = {r.rid for r in group}
        for item in res.items:
            if item.rid not in wanted:
                continue
            verdicts += [CriterionVerdict(rid=item.rid, criterion=v.criterion, status=v.status) for v in item.verdicts]
            top = sorted(item.findings, key=lambda f: _RANK[f.severity.value])[:MAX_PER_REQUIREMENT]
            findings += [Finding(rids=[item.rid], criterion=f.criterion, severity=f.severity, quote=f.quote,
                                 explanation=f.explanation, question=f.question, suggestion=f.suggestion,
                                 sources=[Source.INSPECTOR]) for f in top]
    if len(failed) == len(reqs):
        raise LLMFailure("inspector", "все группы требований завершились ошибкой")
    return verdicts, findings, failed
