"""Command line: reqaudit <input> <output> [options]."""
from __future__ import annotations

import asyncio
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Optional

import typer
from dotenv import load_dotenv

from reqaudit import pipeline
from reqaudit.answers import write_questions
from reqaudit.models import AuditResult, RunMeta
from reqaudit.report import render
from reqaudit.version import agent_version

app = typer.Typer(add_completion=False, help="ReqAudit — проверка качества требований (ISO/IEC/IEEE 29148, IEEE 830).")
INPUT_FORMAT = {".pdf": "pdf", ".docx": "docx", ".md": "md", ".markdown": "md", ".html": "html"}


@app.command()
def main(
    input_path: Annotated[Path, typer.Argument(help="Файл требований (PDF, DOCX, MD, TXT)")],
    output_path: Annotated[Path, typer.Argument(help="Куда записать отчёт; рядом ляжет .json")],
    fmt: Annotated[Optional[str], typer.Option("--format", help="md | html | same (как входной файл)")] = None,
    runs: Annotated[int, typer.Option(min=1, max=5, help="Число прогонов LLM-этапов (консенсус)")] = 1,
    profile: Annotated[Optional[str], typer.Option(help="dev (claude-haiku-5-5) | final (claude-opus-5-5)")] = None,
    no_ocr: Annotated[bool, typer.Option("--no-ocr", help="Не распознавать сканы")] = False,
    max_cost: Annotated[Optional[float], typer.Option(help="Лимит стоимости прогона, $")] = None,
    answers: Annotated[Optional[Path], typer.Option(help="Файл с ответами автора (<отчёт>.questions.md)")] = None,
) -> None:
    load_dotenv()
    if not os.getenv("ANTHROPIC_API_KEY"):
        typer.echo("Внимание: ключ ANTHROPIC_API_KEY не найден (см. .env.example). Отчёт будет неполным: "
                   "только детерминированные проверки без LLM.", err=False)
    profile = profile or os.getenv("REQAUDIT_PROFILE", "dev")
    chosen = render.resolve_format(output_path, fmt, INPUT_FORMAT.get(input_path.suffix.lower(), "md"))
    trace = output_path.with_suffix(".trace.jsonl")
    if trace.exists():
        trace.unlink()
    code = 0
    try:
        result = asyncio.run(pipeline.run(input_path, profile=profile, runs=runs, ocr=not no_ocr,
                                          max_cost=max_cost, trace_path=trace, answers_path=answers))
        code = 2 if result.diagnostic else (3 if result.meta.partial_reason else 0)
    except Exception as e:  # last resort: still leave a report behind
        traceback.print_exc()
        now = datetime.now(timezone.utc)
        result = AuditResult(meta=RunMeta(doc_name=input_path.name, sha256=None, started_at=now, finished_at=now,
                                          agent_version=agent_version(), profile=profile, runs=runs, models={},
                                          partial_reason=f"внутренняя ошибка агента: {type(e).__name__}: {e}"))
        code = 1
    paths = render.write(result, output_path, chosen)
    q = write_questions(result, output_path.with_suffix(".questions.md"))
    for p in paths + ([q] if q else []):
        typer.echo(f"Записано: {p}")
    if result.readiness:
        typer.echo(f"Вердикт: {result.readiness.value}; находок: {len(result.findings)}; "
                   f"стоимость: ${sum(u.cost_usd for u in result.meta.usage):.3f}")
    raise typer.Exit(code=code)
