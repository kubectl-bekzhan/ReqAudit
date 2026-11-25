"""Consensus over N runs annotates confidence; it filters only unstable minor findings.

Runs often label the same defect with different criteria, so votes count *places* (span overlap), not criteria.
"""
from __future__ import annotations

from reqaudit.models import Finding, Severity

MIN_CONFIDENCE_FOR_CRITICAL = 2 / 3
from reqaudit.verify.dedup import merge
from reqaudit.verify.spans import overlap

MIN_CONFIDENCE_FOR_MINOR = 0.5


def annotate(runs: list[list[Finding]]) -> tuple[list[Finding], list[Finding]]:
    n = len(runs)
    merged = merge([f for run in runs for f in run])
    if n <= 1:
        return [f.model_copy(update={"confidence": 1.0}) for f in merged], []
    kept: list[Finding] = []
    dropped: list[Finding] = []
    for f in merged:
        votes = sum(1 for run in runs
                    if any(g.location and f.location and overlap(g.location, f.location) for g in run))
        conf = votes / n
        if f.severity == Severity.MINOR and conf < MIN_CONFIDENCE_FOR_MINOR:
            dropped.append(f.model_copy(update={"confidence": conf, "dropped_reason": f"нестабильна: {votes}/{n}"}))
        else:
            update = {"confidence": conf}
            if f.severity == Severity.CRITICAL and conf < MIN_CONFIDENCE_FOR_CRITICAL - 1e-9:
                update["severity"] = Severity.MAJOR  # one run alone must not flip the verdict
            kept.append(f.model_copy(update=update))
    return kept, dropped
