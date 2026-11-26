"""Jira CSV export: one issue per critical/major finding (import via Jira 'External System Import → CSV')."""
from __future__ import annotations

import csv
from pathlib import Path

from reqaudit.models import AuditResult, Severity
from reqaudit.report import labels
from reqaudit.report.render import _where

PRIORITY = {Severity.CRITICAL: "Highest", Severity.MAJOR: "High"}


def write_jira(r: AuditResult, path: Path) -> Path | None:
    important = [f for f in r.findings if f.severity in PRIORITY]
    if r.diagnostic or not important:
        return None
    with path.open("w", encoding="utf-8-sig", newline="") as fh:  # BOM: Excel and Jira read UTF-8 correctly
        w = csv.DictWriter(fh, fieldnames=["Summary", "Description", "Priority", "Labels"])
        w.writeheader()
        for f in important:
            summary = " ".join(f.explanation.split())
            summary = summary if len(summary) <= 120 else summary[:117].rsplit(" ", 1)[0] + "…"
            desc = [f"Документ: {r.meta.doc_name}", f"Место: {_where(f.location)}",
                    f"Требования: {', '.join(f.rids) or 'набор в целом'}",
                    f"Критерий: {labels.CRITERION[f.criterion]} ({labels.SEVERITY[f.severity]})",
                    f"Цитата: «{' '.join(f.quote.split())}»", "", f.explanation, "", f"Вопрос автору: {f.question}"]
            if f.suggestion:
                desc += ["", f"Предлагаемая формулировка: {f.suggestion}"]
            tags = ["reqaudit", f.severity.value, f.criterion.value] + (["fintech"] if f.category == "fintech" else [])
            w.writerow({"Summary": f"[{f.fid}] {summary}", "Description": "\n".join(desc),
                        "Priority": PRIORITY[f.severity], "Labels": " ".join(tags)})
    return path
