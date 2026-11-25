"""Readiness verdict. Stub until Task 13."""
from reqaudit.models import Finding, ReadinessVerdict


def decide(findings: list[Finding]) -> tuple[ReadinessVerdict, list[str]]:
    return ReadinessVerdict.READY, []
