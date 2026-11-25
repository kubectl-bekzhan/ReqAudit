"""Readiness verdict is computed by code from severities, never by the model."""
from __future__ import annotations

from reqaudit.models import Finding, ReadinessVerdict, Severity
from reqaudit.verify.dedup import SEVERITY_RANK

TOP_N = 5


def decide(findings: list[Finding]) -> tuple[ReadinessVerdict, list[str]]:
    severities = {f.severity for f in findings}
    if Severity.CRITICAL in severities:
        verdict = ReadinessVerdict.NOT_READY
    elif Severity.MAJOR in severities:
        verdict = ReadinessVerdict.READY_WITH_REMARKS
    else:
        verdict = ReadinessVerdict.READY
    ranked = sorted(findings, key=lambda f: (SEVERITY_RANK[f.severity], -len(f.rids),
                                             f.location.char_start if f.location else 10**9))
    top = [f"{f.fid}: {f.suggestion or f.question}" for f in ranked][:TOP_N]
    return verdict, top
