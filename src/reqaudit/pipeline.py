"""Pipeline: Ingest -> Segment -> Rules -> (Inspector || Set Analyzer) x runs -> Ground -> Consensus -> Dedup -> Critic -> Verdict.

Any LLM failure or budget stop degrades to a partial report (rules always run); input problems give a diagnostic report.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from reqaudit import answers as answers_io
from reqaudit import ingest, rules
from reqaudit.ingest.ocr import ocr_pdf
from reqaudit.ingest.text import build_document
from reqaudit.llm import answers as answers_llm
from reqaudit.llm import critic, grouping, inspector, set_analyzer
from reqaudit.llm.client import LLM, BudgetExceeded, LLMFailure
from reqaudit.models import (AuditResult, CriterionVerdict, Diagnostic, DiagnosticCode, Document, Finding,
                             IngestError, ReqType, Requirement, RunMeta)
from reqaudit.report import verdict
from reqaudit.segment import segment
from reqaudit.segment.structure import candidates
from reqaudit.verify import consensus, dedup, grounding
from reqaudit.verify.tidy import tidy
from reqaudit.version import agent_version

SET_PASS_RU = {"consistency": "согласованность", "completeness": "полнота", "traceability": "трассируемость",
               "checklist": "чек-лист", "fintech": "финтех-риски"}
SOFT_ERRORS = (LLMFailure, BudgetExceeded)


def _reason(stage: str, e: Exception) -> str:
    detail = e.reason if isinstance(e, LLMFailure) else str(e)
    return f"{stage}: {detail}"


async def _load(path: Path, llm, ocr: bool) -> Document:
    try:
        return ingest.load(path)
    except IngestError as e:
        if not (ocr and e.diagnostic.code == DiagnosticCode.NO_TEXT):
            raise
    data = path.read_bytes()
    text = await ocr_pdf(llm, data)
    return build_document(path, data, text, "pdf", ocr_used=True,
                          warnings=["Текст получен распознаванием скана: возможны неточности цитат."])


def _fallback_requirements(doc: Document) -> list[Requirement]:
    return [Requirement(rid=f"R-{i:02d}", doc_id=c.doc_id, type=ReqType.OTHER, quote=c.text, summary=c.text[:120],
                        block_ids=c.block_ids, location=c.location) for i, c in enumerate(candidates(doc), 1)]


async def _one_run(doc: Document, reqs: list[Requirement], llm, partial: list[str], notes: str = ""):
    ins, st = await asyncio.gather(inspector.inspect(doc, reqs, llm, notes=notes),
                                   set_analyzer.analyze(doc, reqs, llm, notes=notes),
                                   return_exceptions=True)
    verdicts: list[CriterionVerdict] = []
    found: list[Finding] = []
    if isinstance(ins, SOFT_ERRORS):
        partial.append(_reason("инспектор", ins))
    elif isinstance(ins, BaseException):
        raise ins
    else:
        verdicts, found, failed = ins
        if failed:
            partial.append(f"инспектор не проверил: {', '.join(failed)}")
    if isinstance(st, SOFT_ERRORS):
        partial.append(_reason("анализ набора", st))
        st = set_analyzer.SetAnalysis()
    elif isinstance(st, BaseException):
        raise st
    elif st.failures:
        partial.append("анализ набора: не выполнены проходы " + ", ".join(SET_PASS_RU.get(f, f) for f in st.failures))
    kept, dropped = grounding.ground(doc, found + st.findings)
    return verdicts, st, kept, dropped


async def run(input_path: Path, *, profile: str, runs: int, ocr: bool, max_cost: float | None,
              trace_path: Path | None = None, llm=None, answers_path: Path | None = None,
              progress=None, effort: str | None = None) -> AuditResult:
    say = progress or (lambda msg: None)
    llm = llm or LLM(profile, max_cost=max_cost, effort=effort)
    llm.trace_path = trace_path
    input_path = Path(input_path)
    meta = RunMeta(doc_name=input_path.name, sha256=None, started_at=datetime.now(timezone.utc),
                   agent_version=agent_version(), profile=profile, runs=runs, models=llm.models(), effort=effort)

    def finish(**kw) -> AuditResult:
        meta.finished_at, meta.usage, meta.models = datetime.now(timezone.utc), list(llm.usage), llm.models()
        return AuditResult(meta=meta, **kw)

    partial: list[str] = []
    say("Загрузка документа")
    try:
        doc = await _load(input_path, llm, ocr)
    except IngestError as e:
        return finish(diagnostic=e.diagnostic)
    except SOFT_ERRORS as e:
        no_key = isinstance(e, LLMFailure) and "ключ" in e.reason
        return finish(diagnostic=Diagnostic(
            code=DiagnosticCode.NO_TEXT, message=f"Распознавание скана не удалось ({_reason('распознавание', e)}).",
            hint=("Для распознавания скана нужен ключ ANTHROPIC_API_KEY в .env (см. .env.example), либо передайте "
                  "документ с текстовым слоем.") if no_key else
                 ("Проверьте доступ к API и лимит стоимости и повторите, либо передайте документ с текстовым слоем.")))
    meta.sha256, meta.ocr_used = doc.source_sha256, doc.ocr_used

    say("Нарезка требований")
    try:
        reqs = await segment(doc, llm)
    except SOFT_ERRORS as e:
        partial.append(_reason("нарезка", e))
        reqs = _fallback_requirements(doc)
    say(f"Правила: выделено требований {len(reqs)}")
    rule_findings = rules.run_all(doc, reqs)
    author_answers = answers_io.parse_answers(answers_path) if answers_path else []
    notes = answers_io.render_notes(author_answers)

    say(f"Проверка требований и набора: прогон 1 из {runs}")
    results = [await _one_run(doc, reqs, llm, partial, notes)]  # first run alone: it writes the prompt caches
    if runs > 1:
        say(f"Проверка требований и набора: прогоны 2–{runs} из {runs}")
        results += await asyncio.gather(*(_one_run(doc, reqs, llm, partial, notes) for _ in range(runs - 1)))

    verdicts = next((v for v, *_ in results if v), [])
    set_result = next((s for _, s, *_ in results if s.checklist or s.traceability or s.findings),
                      set_analyzer.SetAnalysis())
    seen: set[str] = set()
    ground_dropped = []
    for *_, dropped in results:
        for f in dropped:
            if f.quote not in seen:
                seen.add(f.quote)
                ground_dropped.append(f)

    llm_kept, unstable = consensus.annotate([kept for _, _, kept, _ in results])
    merged = dedup.merge(rule_findings + llm_kept)
    say(f"Критик: проверка {len(merged)} находок")
    try:
        findings, critic_dropped = await critic.review(doc, merged, llm, notes=notes)
    except SOFT_ERRORS as e:
        partial.append(_reason("критик", e))
        findings, critic_dropped = merged, []
    say(f"Группировка: {len(findings)} находок → проблемы")
    try:
        findings = await grouping.group(doc, findings, llm, notes=notes)
    except BudgetExceeded as e:
        partial.append(_reason("группировка", e))
    findings = dedup.renumber(tidy(findings))
    if author_answers:
        say(f"Учёт ответов автора: {len(author_answers)}")
    try:
        outcomes = await answers_llm.assess(doc, author_answers, llm)
    except BudgetExceeded as e:
        partial.append(_reason("учёт ответов", e))
        outcomes = []
    meta.partial_reason = "; ".join(dict.fromkeys(partial)) or None
    readiness, top = verdict.decide(findings, partial=bool(partial))
    say("Готово")
    return finish(requirements=reqs, verdicts=verdicts, findings=findings,
                  dropped=[f.model_copy(update={"fid": ""}) for f in ground_dropped + unstable + critic_dropped],
                  checklist=set_result.checklist,
                  traceability=set_result.traceability, proposed_ac=set_result.proposed_ac, answers=outcomes,
                  readiness=readiness, top_fixes=top)
