"""LLM classification of structural candidates. The model labels; quotes always come from the document."""
from __future__ import annotations

import re
from pathlib import Path

from reqaudit.llm.client import LLMFailure
from reqaudit.llm.schemas import ClassifyItem, ClassifyOut
from reqaudit.models import Document, ReqType, Requirement
from reqaudit.segment.structure import Candidate, candidates

BATCH = 40
PROMPT = (Path(__file__).resolve().parents[1] / "prompts" / "classify.md").read_text(encoding="utf-8")


def _plain(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"(\*\*|__|`)", "", s)).strip()


def _task(batch: list[tuple[int, Candidate]]) -> str:
    lines = ["Фрагменты для классификации:"]
    for idx, c in batch:
        section = " › ".join(c.section_path[-2:]) or "—"
        lines.append(f"[{idx}] (раздел: {section}) {c.text}")
    return "\n".join(lines)


def _fallback(c: Candidate) -> ClassifyItem:
    return ClassifyItem(idx=-1, kind="requirement", type=ReqType.OTHER, summary=_plain(c.text)[:120])


async def segment(doc: Document, llm) -> list[Requirement]:
    cands = list(enumerate(candidates(doc)))
    batches = [cands[i:i + BATCH] for i in range(0, len(cands), BATCH)]
    results = await llm.structured_many("classify", system=PROMPT, document=doc.text,
                                        tasks=[_task(b) for b in batches], schema=ClassifyOut)
    labels: dict[int, ClassifyItem] = {}
    for batch, res in zip(batches, results):
        wanted = {idx for idx, _ in batch}
        if not isinstance(res, LLMFailure):
            labels.update({it.idx: it for it in res.items if it.idx in wanted})
    reqs: list[Requirement] = []
    for idx, c in cands:
        item = labels.get(idx) or _fallback(c)
        if item.kind != "requirement":
            continue
        reqs.append(Requirement(rid=f"R-{len(reqs) + 1:02d}", doc_id=c.doc_id, type=item.type, quote=c.text,
                                summary=item.summary.strip()[:160] or _plain(c.text)[:120],
                                block_ids=c.block_ids, location=c.location))
    return reqs
