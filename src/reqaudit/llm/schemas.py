"""Structured-output schemas for LLM stages (what the model returns, before grounding)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from reqaudit.models import Criterion, ProposedAC, ReqType, Severity, TraceRow, VerdictStatus


class ClassifyItem(BaseModel):
    idx: int
    kind: Literal["requirement", "context", "metadata"]
    type: ReqType
    summary: str


class ClassifyOut(BaseModel):
    items: list[ClassifyItem]


class VerdictOut(BaseModel):
    criterion: Criterion
    status: VerdictStatus


class FindingOut(BaseModel):
    criterion: Criterion
    severity: Severity
    quote: str
    explanation: str
    question: str
    suggestion: str | None


class ReqReview(BaseModel):
    rid: str
    verdicts: list[VerdictOut]
    findings: list[FindingOut]


class InspectOut(BaseModel):
    items: list[ReqReview]


class SetFindingOut(BaseModel):
    criterion: Criterion
    severity: Severity
    quote: str
    explanation: str
    question: str
    suggestion: str | None
    rids: list[str]
    quote_b: str | None


class SetFindingsOut(BaseModel):
    findings: list[SetFindingOut]


class TraceOut(BaseModel):
    rows: list[TraceRow]
    findings: list[SetFindingOut]
    proposed_ac: list[ProposedAC]


class ChecklistItemOut(BaseModel):
    question: str
    answer: Literal["Да", "Нет", "Не требуется"]
    justification: str
    quote: str | None


class ChecklistOut(BaseModel):
    items: list[ChecklistItemOut]


class CriticItem(BaseModel):
    fid: str
    action: Literal["keep", "drop", "adjust"]
    severity: Severity | None
    reason: str


class CriticOut(BaseModel):
    items: list[CriticItem]


class AnswerAssessOut(BaseModel):
    idx: int
    status: Literal["closed", "partial", "open"]
    revised_requirement: str | None
    new_question: str | None


class AnswersOut(BaseModel):
    items: list[AnswerAssessOut]


class ProblemGroup(BaseModel):
    fids: list[str]
    explanation: str
    question: str
    suggestion: str | None


class GroupOut(BaseModel):
    groups: list[ProblemGroup]
