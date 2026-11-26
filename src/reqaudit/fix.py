"""--fix: a corrected copy of the requirements document (clean and redline).

The model never rewrites the document: code splices proposed wording into the exact span of each requirement.
Sources, by priority: revised wording from the author's answers, then suggestions of critical/major findings.
Table rows and code blocks are not replaced automatically (they are listed as skipped).
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from reqaudit.models import AnswerOutcome, BlockKind, Document, Finding, Requirement, Severity

_MARKER = re.compile(r"[ \t]*(?:[*+-]|\d{1,3}[.)])[ \t]+")  # used with .match(text, pos): no ^ anchor
_RANK = {Severity.CRITICAL: 0, Severity.MAJOR: 1}
# Suggestions phrased as instructions ("Добавить…", "Укажите…") are advice, not replacement wording: splicing them would
# delete the original requirement. They are listed for manual editing instead.
_INSTRUCTION = re.compile(r"^\s*(добав|дополн|укаж|указ|уточн|опиш|описат|определ|введ|ввест|предусмотр|разбе|раздел|"
                          r"замен|исправ|удал|перенес|согласу|зафиксир|рекоменд|следует|необходимо|нужно)", re.IGNORECASE)


class Replacement(BaseModel):
    rid: str
    start: int
    end: int
    old: str
    new: str
    source: str  # "ответ автора" | "F-xxx"


class Skipped(BaseModel):
    rid: str
    reason: str
    proposal: str


class FixPlan(BaseModel):
    replacements: list[Replacement] = []
    skipped: list[Skipped] = []


MIN_COVERAGE = 0.6
_STOP = {"который", "которая", "которые", "также", "должен", "должна", "должно", "если", "когда"}


def _stems(text: str) -> set[str]:
    words = re.findall(r"[\wЁё]+", text.lower().replace("ё", "е"))
    return {w[:5] for w in words if len(w) >= 5 and w not in _STOP and not w.isdigit()}


def coverage(old: str, new: str) -> float:
    """Share of the original requirement's content words (by 5-letter stem) that survive in the new wording."""
    o = _stems(re.sub(r"\*\*[^*]+\*\*", " ", old))
    return 1.0 if not o else len(o & _stems(new)) / len(o)


def _with_id(req: Requirement, text: str) -> str:
    text = " ".join(text.split())
    if req.doc_id and not req.doc_id.isdigit() and req.doc_id not in text[: len(req.doc_id) + 6]:
        return f"**{req.doc_id}.** {text}"
    return text


def _span(doc: Document, req: Requirement) -> tuple[int, int] | None:
    kinds = {b.id: b.kind for b in doc.blocks}
    first = kinds.get(req.block_ids[0]) if req.block_ids else None
    if first not in (BlockKind.LIST_ITEM, BlockKind.PARAGRAPH) or len(req.block_ids) > 1:
        return None
    if req.location.line_end != req.location.line_start:  # multi-line blocks: splicing would merge their lines
        return None
    start, end = req.location.char_start, req.location.char_end
    if first == BlockKind.LIST_ITEM and (m := _MARKER.match(doc.text, start)):
        start = m.end()
    return start, end


def plan_fixes(doc: Document, reqs: list[Requirement], findings: list[Finding],
               answers: list[AnswerOutcome]) -> FixPlan:
    by_rid = {r.rid: r for r in reqs}
    proposals: dict[str, tuple[str, str]] = {}  # rid -> (text, source)
    for a in answers:
        if not (a.revised_requirement and a.location):
            continue
        req = next((r for r in reqs if r.location.char_start <= a.location.char_start < r.location.char_end), None)
        if req and req.rid not in proposals:
            proposals[req.rid] = (a.revised_requirement, "ответ автора")
    for f in sorted((f for f in findings if f.severity in _RANK and f.suggestion and f.rids),
                    key=lambda f: _RANK[f.severity]):
        rid = f.rids[0]
        if rid in by_rid and rid not in proposals:
            proposals[rid] = (f.suggestion, f.fid)
    plan = FixPlan()
    for rid, (text, source) in proposals.items():
        req = by_rid[rid]
        if _INSTRUCTION.match(text):
            plan.skipped.append(Skipped(rid=rid, reason="рекомендация, а не готовая формулировка — внесите вручную",
                                        proposal=" ".join(text.split())))
            continue
        span = _span(doc, req)
        if span is None:
            plan.skipped.append(Skipped(rid=rid, reason="строка таблицы или многострочный блок — внесите вручную",
                                        proposal=" ".join(text.split())))
            continue
        old = doc.text[span[0]:span[1]]
        if coverage(old, text) < MIN_COVERAGE:
            plan.skipped.append(Skipped(rid=rid, reason="правка затрагивает только часть исходного требования — "
                                        "объедините вручную, чтобы не потерять остальные правила",
                                        proposal=" ".join(text.split())))
            continue
        plan.replacements.append(Replacement(rid=rid, start=span[0], end=span[1], old=old,
                                             new=_with_id(req, text), source=source))
    plan.replacements.sort(key=lambda r: r.start)
    return plan


def apply_fixes(doc: Document, plan: FixPlan, *, redline: bool) -> str:
    text = doc.text
    for rep in sorted(plan.replacements, key=lambda r: r.start, reverse=True):
        body = re.sub(r"^\*\*[^*]+\*\*\s*", "", rep.new).replace("**", "")  # document ID stays in the struck-out part
        new = f"~~{rep.old.strip()}~~ → **{body}**" if redline else rep.new
        text = text[:rep.start] + new + text[rep.end:]
    return text


def render_redline(doc: Document, plan: FixPlan) -> str:
    head = [f"> **Черновик правок к «{doc.title}»**, подготовлен ReqAudit. Зачёркнуто — было, жирным — предлагается. "
            "Правки внесены только в отдельные пункты; связанные места в других разделах (таблицы API, примеры, "
            "критерии приёмки) аналитик согласует вручную — см. список в конце. После правок запустите повторную "
            "проверку документа.", ""]
    tail = []
    if plan.skipped:
        tail = ["", "---", "", "## Не внесено автоматически", "",
                "| Требование | Причина | Предлагаемая формулировка |", "| :--- | :--- | :--- |"]
        tail += [f"| {s.rid} | {s.reason} | {s.proposal.replace('|', '/')} |" for s in plan.skipped]
    return "\n".join(head) + apply_fixes(doc, plan, redline=True) + "\n".join(tail) + "\n"
