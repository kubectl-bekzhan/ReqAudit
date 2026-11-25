"""Set-level analyzer. Stub until Task 8."""
from pydantic import BaseModel, Field

from reqaudit.models import ChecklistItem, Document, Finding, ProposedAC, Requirement, TraceRow


class SetAnalysis(BaseModel):
    findings: list[Finding] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    traceability: list[TraceRow] = Field(default_factory=list)
    proposed_ac: list[ProposedAC] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)


async def analyze(doc: Document, reqs: list[Requirement], llm) -> SetAnalysis:
    return SetAnalysis()
