"""Render AuditResult to Markdown (primary), HTML, and JSON. DOCX/PDF are optional (see SUPPORTED)."""
from __future__ import annotations

import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path
from zoneinfo import ZoneInfo

import markdown as md_lib
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from reqaudit.models import AuditResult, Finding, Location, Severity, VerdictStatus
from reqaudit.report import labels

TEMPLATES = Path(__file__).parent / "templates"
SUPPORTED = {"md", "html"}
SUFFIX_FORMAT = {".md": "md", ".markdown": "md", ".html": "html", ".htm": "html", ".docx": "docx", ".pdf": "pdf"}
EXT = {"md": ".md", "html": ".html", "docx": ".docx", "pdf": ".pdf"}
TZ = ZoneInfo("Asia/Almaty")
CSS = """body{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;
line-height:1.5;color:#1d1d1f}table{border-collapse:collapse;width:100%;margin:.8rem 0;font-size:.92rem}
th,td{border:1px solid #d0d0d5;padding:.35rem .5rem;vertical-align:top;text-align:left}th{background:#f3f3f6}
blockquote{margin:.6rem 0;padding:.4rem .9rem;border-left:4px solid #8a8af0;background:#f6f6fd}
code{background:#f1f1f4;padding:0 .25rem;border-radius:3px}h2{border-bottom:2px solid #e3e3ea;padding-bottom:.25rem;margin-top:2.2rem}
sub{color:#666}"""


def resolve_format(output_path: Path, fmt: str | None, input_format: str) -> str:
    if fmt == "same":
        chosen = {"txt": "md"}.get(input_format, input_format)
    elif fmt:
        chosen = fmt.lower()
    else:
        chosen = SUFFIX_FORMAT.get(output_path.suffix.lower(), "md")
    if chosen not in EXT:
        chosen = "md"
    if chosen not in SUPPORTED:
        print(f"Формат {chosen} пока не поддерживается, отчёт будет записан в Markdown.", file=sys.stderr)
        chosen = "md"
    return chosen


def _where(loc: Location | None) -> str:
    if loc is None:
        return "место не определено"
    sec = " › ".join(loc.section_path[-2:]) or "начало документа"
    pos = f"стр. {loc.page}" if loc.page else (f"строка {loc.line_start}" if loc.line_start == loc.line_end
                                               else f"строки {loc.line_start}–{loc.line_end}")
    return f"{sec}, {pos}"


def _cell(s: str) -> str:
    return " ".join(str(s).split()).replace("|", "/")


def _context(r: AuditResult) -> dict:
    rids = {q.rid for q in r.requirements}
    important = [f for f in r.findings if f.severity != Severity.MINOR]
    minors = [f for f in r.findings if f.severity == Severity.MINOR]
    by_rid: dict[str, list[Finding]] = {}
    set_findings: list[Finding] = []
    for f in important:
        if f.criterion.value.startswith("set_") or not f.rids or f.rids[0] not in rids:
            set_findings.append(f)
        else:
            by_rid.setdefault(f.rids[0], []).append(f)

    verdict_map: dict[str, dict] = {}
    for v in r.verdicts:
        verdict_map.setdefault(v.rid, {})[v.criterion] = v.status

    confirmed = {(rid, f.criterion) for f in r.findings for rid in f.rids}

    def matrix_row(rid: str) -> str:
        """✗ only where a kept, quoted finding exists; a model 'violation' without one is shown as '?'."""
        vs = verdict_map.get(rid, {})
        cells = []
        for c in labels.REQUIREMENT_CRITERIA:
            if (rid, c) in confirmed:
                cells.append("✗")
            elif vs.get(c) == VerdictStatus.VIOLATION:
                cells.append("?")
            elif c in vs:
                cells.append(labels.STATUS_MARK[vs[c]])
            else:
                cells.append(" ")
        return " | ".join(cells)

    questions: OrderedDict[str, list[Finding]] = OrderedDict()
    for f in sorted(important, key=lambda f: f.location.char_start if f.location else 10**9):
        sec = " › ".join(f.location.section_path[-2:]) if f.location and f.location.section_path else "Документ в целом"
        questions.setdefault(sec, []).append(f)

    counts = Counter(f.severity.value for f in r.findings)
    usage = r.meta.usage
    tokens_in = sum(u.input_tokens + u.cache_write_tokens for u in usage)
    tokens = f"{tokens_in:,} / {sum(u.output_tokens for u in usage):,} / {sum(u.cache_read_tokens for u in usage):,}"
    duration = "—"
    if r.meta.finished_at:
        sec = int((r.meta.finished_at - r.meta.started_at).total_seconds())
        duration = f"{sec // 60} мин {sec % 60} с"
    covered = {t.rid for t in r.traceability if t.acceptance_rids}
    uncovered = [t.rid for t in r.traceability if t.rid not in covered]
    reasons = {
        "not_ready": f"Найдено критичных дефектов: {counts.get('critical', 0)}. По документу нельзя однозначно начать "
                     "разработку и тестирование, пока они не устранены.",
        "ready_with_remarks": "Критичных дефектов нет, но существенные замечания повышают риск неверной реализации; "
                              "их стоит устранить до начала тестирования.",
        "ready": "Существенных дефектов не найдено; документ можно передавать в разработку.",
    }
    by_crit = Counter(labels.CRITERION[f.criterion] for f in r.findings)
    ranked = sorted(important, key=lambda f: (f.severity != Severity.CRITICAL, -len(f.rids)))
    model_names = sorted(set(r.meta.models.values()))
    main_model = next((m for m in model_names if "opus" in m), model_names[0] if model_names else "—")
    return dict(
        r=r,
        title=r.meta.doc_name,
        started=r.meta.started_at.astimezone(TZ).strftime("%d.%m.%Y %H:%M"),
        models=", ".join(f"{k}: `{v}`" for k, v in sorted(r.meta.models.items())) or "—",
        duration=duration,
        tokens=tokens,
        total_cost=sum(u.cost_usd for u in usage),
        crit_by_rid={k: [f for f in fs if f.severity == Severity.CRITICAL] for k, fs in by_rid.items()},
        major_req=[f for fs in by_rid.values() for f in fs if f.severity == Severity.MAJOR],
        set_crit=[f for f in set_findings if f.severity == Severity.CRITICAL],
        set_major=[f for f in set_findings if f.severity == Severity.MAJOR],
        matrix_row=matrix_row,
        fintech=[f for f in r.findings if f.category == "fintech"],
        answers_closed=sum(1 for a in r.answers if a.status == "closed"),
        answers_partial=sum(1 for a in r.answers if a.status == "partial"),
        answer_status=lambda s: {"closed": "закрыт", "partial": "частично", "open": "не закрыт"}[s],
        top3=ranked[:3],
        minors=minors,
        minor_req_count=sum(1 for f in minors if f.rids),
        main_model=f"`{main_model}`" if main_model != "—" else "—",
        top_criteria="; ".join(f"{name} — {n}" for name, n in by_crit.most_common(4)) or "—",
        uncovered=uncovered,
        counts={k: counts.get(k, 0) for k in ("critical", "major", "minor")},
        reqs_with_findings=len({rid for f in r.findings for rid in f.rids if rid in rids}),
        criticals=[f for f in r.findings if f.severity == Severity.CRITICAL],
        questions=list(questions.items()),
        readiness=labels.READINESS[r.readiness] if r.readiness else "не определён",
        verdict_reason=reasons.get(r.readiness.value if r.readiness else "", ""),
        sev=lambda s: labels.SEVERITY[s],
        crit=lambda c: labels.CRITERION[c],
        reqtype=lambda t: labels.REQ_TYPE[t],
        where=_where,
        section=lambda loc: _cell(" › ".join(loc.section_path[-2:]) or "—"),
        sources=lambda f: " + ".join(labels.SOURCE[s] + (f" {f.rule_id}" if s.value == "rule" and f.rule_id else "")
                                     for s in f.sources),
        confidence=lambda f: (f"{round(f.confidence * r.meta.runs)}/{r.meta.runs}" if r.meta.runs > 1
                              else f"{f.confidence:.0%}"),
    )


def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(TEMPLATES), undefined=StrictUndefined, trim_blocks=False,
                      lstrip_blocks=False, keep_trailing_newline=True, autoescape=False)
    env.filters["cell"] = _cell
    env.filters["oneline"] = lambda s: " ".join(str(s).split())
    env.filters["plain"] = lambda s: re.sub(r"(\*\*|__|`)", "", str(s))
    return env


def render_markdown(r: AuditResult) -> str:
    out = _env().get_template("report.md.j2").render(**_context(r))
    while "\n\n\n" in out:
        out = out.replace("\n\n\n", "\n\n")
    return out


def render_html(r: AuditResult) -> str:
    body = md_lib.markdown(render_markdown(r), extensions=["tables", "fenced_code"])
    return (f"<!DOCTYPE html>\n<html lang=\"ru\"><head><meta charset=\"utf-8\"><title>Отчёт ReqAudit: "
            f"{r.meta.doc_name}</title><style>{CSS}</style></head><body>\n{body}\n</body></html>\n")


def write(r: AuditResult, output_path: Path, fmt: str = "md") -> list[Path]:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    target = output_path if SUFFIX_FORMAT.get(output_path.suffix.lower()) == fmt else output_path.with_suffix(EXT[fmt])
    if fmt == "html":
        target.write_text(render_html(r), encoding="utf-8")
    else:
        target.write_text(render_markdown(r), encoding="utf-8")
    json_path = output_path.with_suffix(".json")
    json_path.write_text(r.model_dump_json(indent=2), encoding="utf-8")
    return [target, json_path]
