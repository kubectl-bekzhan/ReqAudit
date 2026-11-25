"""LLM critic. Stub until Task 11."""
from reqaudit.models import Document, Finding


async def review(doc: Document, findings: list[Finding], llm) -> tuple[list[Finding], list[Finding]]:
    return findings, []
