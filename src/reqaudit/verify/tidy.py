"""Final tidy-up of findings before rendering: no self-contradictions, no repeated places."""
from __future__ import annotations

from reqaudit.models import Finding
from reqaudit.verify.spans import overlap


def _tidy_one(f: Finding) -> Finding:
    update: dict = {}
    if f.related_location and f.location and overlap(f.related_location, f.location):
        update["related_quote"], update["related_location"] = None, None
    seen = [loc for loc in (f.location, update.get("related_location", f.related_location)) if loc]
    quotes, locs = [], []
    for q, loc in zip(f.extra_quotes, f.extra_locations):
        if any(overlap(loc, s) for s in seen):
            continue
        seen.append(loc)
        quotes.append(q)
        locs.append(loc)
    if quotes != f.extra_quotes:
        update["extra_quotes"], update["extra_locations"] = quotes, locs
    return f.model_copy(update=update) if update else f


def tidy(findings: list[Finding]) -> list[Finding]:
    return [_tidy_one(f) for f in findings]
