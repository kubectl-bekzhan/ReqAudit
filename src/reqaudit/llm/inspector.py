"""Per-requirement inspector. Stub until Task 7."""
from reqaudit.models import CriterionVerdict, Document, Finding, Requirement


async def inspect(doc: Document, reqs: list[Requirement], llm) -> tuple[list[CriterionVerdict], list[Finding]]:
    return [], []
