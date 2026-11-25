"""Merge findings that point at the same place with compatible criteria; assign final ids."""
from __future__ import annotations

from reqaudit.models import Criterion, Finding, Severity, Source
from reqaudit.verify.spans import overlap

_GROUPS = [
    {Criterion.UNAMBIGUOUS, Criterion.VERIFIABLE},
    {Criterion.COMPLETE, Criterion.SET_COMPLETE},
    {Criterion.CORRECT, Criterion.SET_CONSISTENT},
]
SEVERITY_RANK = {Severity.CRITICAL: 0, Severity.MAJOR: 1, Severity.MINOR: 2}


def criterion_group(c: Criterion) -> frozenset[Criterion]:
    for g in _GROUPS:
        if c in g:
            return frozenset(g)
    return frozenset({c})


def same_defect(a: Finding, b: Finding) -> bool:
    return (a.location is not None and b.location is not None and overlap(a.location, b.location)
            and criterion_group(a.criterion) == criterion_group(b.criterion))


def _is_llm(f: Finding) -> bool:
    return any(s != Source.RULE for s in f.sources)


def _combine(a: Finding, b: Finding) -> Finding:
    text_src = b if (_is_llm(b) and not _is_llm(a)) else a
    severity = min(a.severity, b.severity, key=SEVERITY_RANK.__getitem__)
    return text_src.model_copy(update={
        "severity": severity,
        "sources": list(dict.fromkeys([*a.sources, *b.sources])),
        "rids": list(dict.fromkeys([*a.rids, *b.rids])),
        "rule_id": a.rule_id or b.rule_id,
        "confidence": max(a.confidence, b.confidence),
        "category": a.category or b.category,
    })


def merge(findings: list[Finding]) -> list[Finding]:
    out: list[Finding] = []
    for f in findings:
        for i, g in enumerate(out):
            if same_defect(f, g):
                out[i] = _combine(g, f)
                break
        else:
            out.append(f)
    out.sort(key=lambda f: (SEVERITY_RANK[f.severity], f.location.char_start if f.location else 10**9))
    return [f.model_copy(update={"fid": f"F-{i:03d}"}) for i, f in enumerate(out, start=1)]
