"""LLM critic: drops false positives and recalibrates severity. Fail-open: anything not judged is kept."""
from __future__ import annotations

import re

from reqaudit.llm import prompts
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.schemas import CriticOut
from reqaudit.models import Document, Finding, Source
from reqaudit.report import labels

BATCH = 40


def _task(batch: list[Finding]) -> str:
    lines = ["Находки для проверки:"]
    for f in batch:
        where = " › ".join(f.location.section_path[-2:]) if f.location else "—"
        lines.append(f"[{f.fid}] {f.severity.value} · {labels.CRITERION[f.criterion]} · требования: "
                     f"{', '.join(f.rids) or 'набор'} · место: {where} · уверенность: {f.confidence:.0%}\n"
                     f"Цитата: {f.quote}\nОбъяснение: {f.explanation}\n")
    return "\n".join(lines)


async def review(doc: Document, findings: list[Finding], llm, *, notes: str = "") -> tuple[list[Finding], list[Finding]]:
    to_judge = [f for f in findings if any(s != Source.RULE for s in f.sources)]
    batches = [to_judge[i:i + BATCH] for i in range(0, len(to_judge), BATCH)]
    results = await llm.structured_many("critic", system=prompts.with_criteria("critic"), document=doc.text + notes,
                                        tasks=[_task(b) for b in batches], schema=CriticOut) if batches else []
    decisions = {}
    for res in results:
        if not isinstance(res, LLMFailure):
            decisions.update({it.fid: it for it in res.items})
    quote_of = {f.fid: " ".join(f.quote.split()) for f in findings}

    def readable(reason: str) -> str:
        """Finding ids are renumbered later; name the referenced finding by its quote instead."""
        def sub(m: re.Match) -> str:
            q = quote_of.get(m.group(0))
            return f"«{q[:60]}{'…' if len(q) > 60 else ''}»" if q else "другой находки"
        return re.sub(r"F-\d{3}", sub, reason)

    kept: list[Finding] = []
    dropped: list[Finding] = []
    for f in findings:
        d = decisions.get(f.fid) if any(s != Source.RULE for s in f.sources) else None
        if d is None or d.action == "keep":
            kept.append(f)
        elif d.action == "drop" and Source.RULE in f.sources:
            kept.append(f)  # deterministic rule evidence is a fact; the critic may only recalibrate it
        elif d.action == "drop":
            dropped.append(f.model_copy(update={"dropped_reason": f"критик: {readable(d.reason)}"}))
        else:
            kept.append(f.model_copy(update={"severity": d.severity or f.severity}))
    return kept, dropped
