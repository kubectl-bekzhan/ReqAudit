"""Score a ReqAudit report (JSON) against gold defects.

Usage:
  uv run python -m eval.score reports/x.json [--gold eval/gold/requirements.yaml] [--doc examples/requirements.md]
  uv run python -m eval.score --compare a.json b.json c.json        # stability across runs
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import yaml
from pydantic import BaseModel

from reqaudit.ingest import load
from reqaudit.models import AuditResult, BlockKind, Criterion, Document, Finding, Location, Severity
from reqaudit.verify.dedup import criterion_group
from reqaudit.verify.grounding import REASON_NOT_FOUND, REASON_TOO_SHORT, locate
from reqaudit.verify.spans import overlap

ROOT = Path(__file__).resolve().parents[1]
_EXTRA_GROUPS = [{Criterion.TRACEABLE, Criterion.SET_VALIDATABLE}]


class GoldItem(BaseModel):
    id: str
    anchor: str
    also: list[str] = []  # other acceptable places (e.g. the other side of a contradiction)
    criteria: list[Criterion]
    severity: Severity
    note: str = ""


class MatchResult(BaseModel):
    recall_place: float
    recall_strict: float
    matched: list[str]
    matched_strict: list[str]
    missed_gold: list[str]
    unmatched_findings: list[str]


def load_gold(path: Path) -> list[GoldItem]:
    return [GoldItem(**g) for g in yaml.safe_load(path.read_text(encoding="utf-8"))]


def _compatible(c: Criterion, gold: list[Criterion]) -> bool:
    groups = [criterion_group(c)] + [frozenset(g) for g in _EXTRA_GROUPS if c in g]
    return any(g in grp for g in gold for grp in groups)


def _anchor_spans(doc: Document, g: GoldItem) -> list[Location]:
    spans = []
    for a in [g.anchor, *g.also]:
        loc = locate(doc, a)
        if loc is None:
            raise ValueError(f"gold anchor not found in document: {g.id}: {a}")
        row = next((b for b in doc.blocks if b.kind == BlockKind.TABLE_ROW
                    and b.location.char_start <= loc.char_start < b.location.char_end), None)
        spans.append(row.location if row else loc)  # a defect in a table row may be quoted from any cell
    return spans


def match(findings: list[Finding], gold: list[GoldItem], doc: Document) -> MatchResult:
    matched, strict, used = [], [], set()
    for g in gold:
        spans = _anchor_spans(doc, g)
        def hit(loc):
            return loc is not None and any(overlap(loc, s) or (s.char_start <= loc.char_start and loc.char_end <= s.char_end)
                                           for s in spans)
        hits = [i for i, f in enumerate(findings)
                if hit(f.location) or hit(f.related_location) or any(hit(x) for x in f.extra_locations)]
        if hits:
            matched.append(g.id)
            used.update(hits)
            if any(_compatible(findings[i].criterion, g.criteria) for i in hits):
                strict.append(g.id)
    n = max(1, len(gold))
    return MatchResult(recall_place=len(matched) / n, recall_strict=len(strict) / n, matched=matched,
                       matched_strict=strict, missed_gold=[g.id for g in gold if g.id not in matched],
                       unmatched_findings=[f.fid or f.quote[:40] for i, f in enumerate(findings) if i not in used])


def jaccard_stability(runs: list[list[Finding]]) -> float:
    """Mean pairwise Jaccard over places: a finding of run A is 'shared' if it overlaps any finding of run B."""
    scores = []
    for a, b in itertools.combinations(runs, 2):
        if not a and not b:
            scores.append(1.0)
            continue
        shared_a = sum(1 for f in a if any(f.location and g.location and overlap(f.location, g.location) for g in b))
        shared_b = sum(1 for g in b if any(f.location and g.location and overlap(f.location, g.location) for f in a))
        shared = (shared_a + shared_b) / 2
        scores.append(shared / (len(a) + len(b) - shared) if (len(a) + len(b) - shared) else 1.0)
    return sum(scores) / len(scores) if scores else 1.0


def grounded_share(r: AuditResult) -> float:
    ungrounded = sum(1 for f in r.dropped if f.dropped_reason in (REASON_NOT_FOUND, REASON_TOO_SHORT))
    total_llm = sum(1 for f in r.findings if any(s.value != "rule" for s in f.sources)) + ungrounded
    return 1.0 - ungrounded / total_llm if total_llm else 1.0


def _read(path: Path) -> AuditResult:
    return AuditResult.model_validate_json(path.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("reports", nargs="+", type=Path)
    ap.add_argument("--gold", type=Path, default=ROOT / "eval" / "gold" / "requirements.yaml")
    ap.add_argument("--doc", type=Path, default=ROOT / "examples" / "requirements.md")
    ap.add_argument("--compare", action="store_true")
    a = ap.parse_args()
    results = [_read(p) for p in a.reports]
    if a.compare:
        print(json.dumps({"stability_jaccard": round(jaccard_stability([r.findings for r in results]), 3)}))
        return
    doc, gold = load(a.doc), load_gold(a.gold)
    for path, r in zip(a.reports, results):
        m = match(r.findings, gold, doc)
        sev = {s: sum(1 for f in r.findings if f.severity == s) for s in ("critical", "major", "minor")}
        print(json.dumps({
            "report": str(path), "findings": len(r.findings), **sev,
            "recall_place": round(m.recall_place, 3), "recall_strict": round(m.recall_strict, 3),
            "grounded_share": round(grounded_share(r), 3), "missed": m.missed_gold,
            "unmatched_findings": len(m.unmatched_findings),
            "cost_usd": round(sum(u.cost_usd for u in r.meta.usage), 4),
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
