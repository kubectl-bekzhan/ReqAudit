"""Command line: reqaudit <input> <output> [options]."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Annotated, Optional

import typer
from dotenv import load_dotenv

from reqaudit import pipeline
from reqaudit.report import render

app = typer.Typer(add_completion=False, help="ReqAudit — проверка качества требований (ISO/IEC/IEEE 29148, IEEE 830).")


@app.command()
def main(
    input_path: Annotated[Path, typer.Argument(help="Файл требований (PDF, MD, TXT, DOCX)")],
    output_path: Annotated[Path, typer.Argument(help="Куда записать отчёт; рядом ляжет .json")],
    fmt: Annotated[Optional[str], typer.Option("--format", help="md|html|docx|pdf|same")] = None,
    runs: Annotated[int, typer.Option(min=1, max=5, help="Число прогонов LLM-этапов (консенсус)")] = 1,
    profile: Annotated[Optional[str], typer.Option(help="dev | final")] = None,
    no_ocr: Annotated[bool, typer.Option("--no-ocr", help="Не распознавать сканы")] = False,
    max_cost: Annotated[Optional[float], typer.Option(help="Лимит стоимости прогона, $")] = None,
) -> None:
    load_dotenv()
    profile = profile or os.getenv("REQAUDIT_PROFILE", "dev")
    trace = output_path.with_suffix(".trace.jsonl")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result = asyncio.run(pipeline.run(input_path, profile=profile, runs=runs, ocr=not no_ocr,
                                      max_cost=max_cost, trace_path=trace))
    paths = render.write(result, output_path, fmt or "md")
    for p in paths:
        typer.echo(f"Записано: {p}")
    raise typer.Exit(code=2 if result.diagnostic else 0)
