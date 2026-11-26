"""Data contract shared by every pipeline stage. Change only by agreement of the whole team."""
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class BlockKind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE_ROW = "table_row"
    CODE = "code"


class Location(BaseModel):
    section_path: list[str]
    line_start: int  # 1-based, in Document.text
    line_end: int
    page: int | None = None
    char_start: int  # offsets in Document.text; overlaps are computed on these, not on lines
    char_end: int


class Block(BaseModel):
    id: str
    kind: BlockKind
    text: str
    location: Location
    table_header: list[str] | None = None


class Document(BaseModel):
    source_path: str
    source_sha256: str
    title: str
    format: Literal["md", "txt", "pdf", "docx"]
    text: str  # normalized markdown; all locations refer to it
    blocks: list[Block]
    ocr_used: bool = False
    warnings: list[str] = Field(default_factory=list)


class DiagnosticCode(StrEnum):
    NOT_FOUND = "not_found"
    EMPTY = "empty"
    UNSUPPORTED_FORMAT = "unsupported_format"
    CORRUPTED = "corrupted"
    ENCRYPTED = "encrypted"
    NO_TEXT = "no_text"
    BAD_ENCODING = "bad_encoding"
    TOO_SHORT = "too_short"
    TOO_LARGE = "too_large"


class Diagnostic(BaseModel):
    code: DiagnosticCode
    message: str
    hint: str


class IngestError(Exception):
    def __init__(self, diagnostic: Diagnostic):
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")
        self.diagnostic = diagnostic


class ReqType(StrEnum):
    FUNCTIONAL = "functional"
    NONFUNCTIONAL = "nonfunctional"
    DATA = "data"
    INTEGRATION = "integration"
    UI = "ui"
    ACCEPTANCE = "acceptance"
    API_CONTRACT = "api_contract"
    GOAL = "goal"
    OTHER = "other"


class Requirement(BaseModel):
    rid: str
    doc_id: str | None
    type: ReqType
    quote: str
    summary: str
    block_ids: list[str]
    location: Location


class Criterion(StrEnum):
    # requirement level (ISO/IEC/IEEE 29148 5.2.5, IEEE 830 4.3)
    NECESSARY = "necessary"
    APPROPRIATE = "appropriate"
    UNAMBIGUOUS = "unambiguous"
    COMPLETE = "complete"
    SINGULAR = "singular"
    FEASIBLE = "feasible"
    VERIFIABLE = "verifiable"
    CORRECT = "correct"
    CONFORMING = "conforming"
    TRACEABLE = "traceable"
    # set level (ISO/IEC/IEEE 29148 5.2.6)
    SET_COMPLETE = "set_complete"
    SET_CONSISTENT = "set_consistent"
    SET_FEASIBLE = "set_feasible"
    SET_COMPREHENSIBLE = "set_comprehensible"
    SET_VALIDATABLE = "set_validatable"
    SET_BOUNDED = "set_bounded"


class Severity(StrEnum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"


class Source(StrEnum):
    RULE = "rule"
    INSPECTOR = "inspector"
    SET_ANALYZER = "set_analyzer"


class Finding(BaseModel):
    fid: str = ""
    rids: list[str] = Field(default_factory=list)  # empty -> set-level finding
    criterion: Criterion
    severity: Severity
    quote: str
    explanation: str
    question: str
    suggestion: str | None = None
    sources: list[Source]
    rule_id: str | None = None
    location: Location | None = None
    category: str | None = None  # e.g. "fintech" for findings of the fintech-risk pass
    related_quote: str | None = None  # the other side of a contradiction
    related_location: Location | None = None
    extra_quotes: list[str] = Field(default_factory=list)  # other places of the same problem (after grouping)
    extra_locations: list[Location] = Field(default_factory=list)
    confidence: float = 1.0
    dropped_reason: str | None = None


class VerdictStatus(StrEnum):
    OK = "ok"
    VIOLATION = "violation"
    NA = "na"


class CriterionVerdict(BaseModel):
    rid: str
    criterion: Criterion
    status: VerdictStatus


class ChecklistItem(BaseModel):
    question: str
    answer: Literal["Да", "Нет", "Не требуется"]
    justification: str
    quote: str | None = None
    location: Location | None = None


class TraceRow(BaseModel):
    goal: str | None
    rid: str
    acceptance_rids: list[str]


class ProposedAC(BaseModel):
    rid: str
    given: str
    when: str
    then: str
    rationale: str


class AuthorAnswer(BaseModel):
    """An author's answer to a clarifying question, anchored to the document by the finding's quote."""
    fid: str
    quote: str
    question: str
    answer: str


class AnswerOutcome(BaseModel):
    question: str
    answer: str
    quote: str
    status: Literal["closed", "partial", "open"]
    revised_requirement: str | None = None
    new_question: str | None = None
    location: Location | None = None


class Usage(BaseModel):
    stage: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    cost_usd: float


class RunMeta(BaseModel):
    doc_name: str
    sha256: str | None
    started_at: datetime
    finished_at: datetime | None = None
    agent_version: str
    profile: str
    runs: int
    effort: str | None = None  # model effort override; None = profile defaults
    models: dict[str, str]
    ocr_used: bool = False
    usage: list[Usage] = Field(default_factory=list)
    partial_reason: str | None = None


class Effort(StrEnum):
    """Claude's own reasoning-effort setting (output_config.effort), applied to the LLM stages."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReadinessVerdict(StrEnum):
    READY = "ready"
    READY_WITH_REMARKS = "ready_with_remarks"
    NOT_READY = "not_ready"
    INCOMPLETE = "incomplete"  # some LLM stages failed and nothing critical was found: no verdict


class AuditResult(BaseModel):
    meta: RunMeta
    diagnostic: Diagnostic | None = None
    requirements: list[Requirement] = Field(default_factory=list)
    verdicts: list[CriterionVerdict] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    dropped: list[Finding] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    traceability: list[TraceRow] = Field(default_factory=list)
    proposed_ac: list[ProposedAC] = Field(default_factory=list)
    answers: list[AnswerOutcome] = Field(default_factory=list)
    readiness: ReadinessVerdict | None = None
    top_fixes: list[str] = Field(default_factory=list)
