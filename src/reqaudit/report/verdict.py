"""Readiness verdict is computed by code from severities, never by the model."""
from __future__ import annotations

from reqaudit.models import Finding, ReadinessVerdict, Severity
from reqaudit.report import labels
from reqaudit.verify.dedup import SEVERITY_RANK

TOP_N = 5


def _short(text: str, limit: int = 140) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def rank(findings: list[Finding]) -> list[Finding]:
    """Most important first: severity, then contradictions and multi-place problems, then document order."""
    return sorted(findings, key=lambda f: (SEVERITY_RANK[f.severity],
                                           -(f.related_location is not None or bool(f.extra_locations)),
                                           f.location.char_start if f.location else 10**9))


def decide(findings: list[Finding], *, partial: bool = False) -> tuple[ReadinessVerdict, list[str]]:
    """A run with failed stages can prove 'not ready' (a critical was found) but never 'ready'."""
    severities = {f.severity for f in findings}
    if Severity.CRITICAL in severities:
        verdict = ReadinessVerdict.NOT_READY
    elif partial:
        verdict = ReadinessVerdict.INCOMPLETE
    elif Severity.MAJOR in severities:
        verdict = ReadinessVerdict.READY_WITH_REMARKS
    else:
        verdict = ReadinessVerdict.READY
    ranked = rank(findings)
    top = [f"{f.fid} ({labels.CRITERION[f.criterion]}): {_short(f.explanation)} → {f.suggestion or f.question}"
           for f in ranked][:TOP_N]
    return verdict, top
