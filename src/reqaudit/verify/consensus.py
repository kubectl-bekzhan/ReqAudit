"""Consensus annotation. Stub until Task 10."""
from reqaudit.models import Finding


def annotate(runs: list[list[Finding]]) -> list[Finding]:
    return [f for run in runs for f in run]
