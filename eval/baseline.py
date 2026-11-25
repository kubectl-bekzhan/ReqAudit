"""Naive baseline: the whole document in one prompt, no segmentation, rules, grounding or critic.

Its findings are grounded here ONLY to measure them (how many quotes are invented), then scored like ReqAudit.
Usage: uv run python -m eval.baseline examples/requirements.md --out reports/baseline.json [--profile dev]
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

from reqaudit.ingest import load
from reqaudit.llm.client import LLM
from reqaudit.llm.schemas import FindingOut
from reqaudit.models import AuditResult, Finding, RunMeta, Source
from reqaudit.verify.dedup import merge
from reqaudit.verify.grounding import ground

PROMPT = ("Проверь техническое задание по критериям качества требований ISO/IEC/IEEE 29148 и IEEE 830. "
          "Верни список дефектов: критерий, важность, цитата из документа, объяснение, вопрос автору, исправление.")


class BaselineOut(BaseModel):
    findings: list[FindingOut]


async def run(path: Path, profile: str) -> AuditResult:
    llm = LLM(profile)
    doc = load(path)
    out = await llm.structured("inspector", system=PROMPT, document=doc.text, task="Найди дефекты.", schema=BaselineOut)
    raw = [Finding(criterion=f.criterion, severity=f.severity, quote=f.quote, explanation=f.explanation,
                   question=f.question, suggestion=f.suggestion, sources=[Source.INSPECTOR]) for f in out.findings]
    kept, dropped = ground(doc, raw)
    now = datetime.now(timezone.utc)
    return AuditResult(meta=RunMeta(doc_name=path.name, sha256=doc.source_sha256, started_at=now, finished_at=now,
                                    agent_version="baseline", profile=profile, runs=1, models=llm.models(),
                                    usage=llm.usage), findings=merge(kept), dropped=dropped)


if __name__ == "__main__":
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("doc", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--profile", default="dev")
    a = ap.parse_args()
    res = asyncio.run(run(a.doc, a.profile))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(res.model_dump_json(indent=2), encoding="utf-8")
    print(f"baseline: kept {len(res.findings)}, invented quotes {len(res.dropped)} -> {a.out}")
