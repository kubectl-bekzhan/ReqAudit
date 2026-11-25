"""Quote grounding. Stub until Task 9."""
from reqaudit.models import Document, Finding


def ground(doc: Document, findings: list[Finding]) -> tuple[list[Finding], list[Finding]]:
    return findings, []
