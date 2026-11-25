"""Clarifying-question loop: write <report>.questions.md, read the author's answers back, render them for the LLM."""
from __future__ import annotations

import re
from pathlib import Path

from reqaudit.models import AuditResult, AuthorAnswer, Severity
from reqaudit.report import labels
from reqaudit.report.render import _where

HEADER = ("# Уточняющие вопросы автору требований\n\n"
          "Впишите ответ после «Ответ:» (можно в несколько строк) и запустите агента повторно:\n"
          "`reqaudit <документ> <новый отчёт> --answers <этот файл>`. На вопросы можно отвечать выборочно; "
          "строки с цитатой не меняйте — по ним ответ привязывается к месту в документе.\n")
_BLOCK = re.compile(r"^## (F-\d+)[^\n]*\n(.*?)(?=^## F-\d+|\Z)", re.M | re.S)


def write_questions(r: AuditResult, path: Path) -> Path | None:
    important = [f for f in r.findings if f.severity != Severity.MINOR]
    if r.diagnostic or not important:
        return None
    parts = [HEADER]
    for f in important:
        parts.append(f"## {f.fid} · {labels.SEVERITY[f.severity]} · {_where(f.location)}\n\n"
                     f"> {' '.join(f.quote.split())}\n\nВопрос: {f.question}\n\nОтвет:\n")
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def parse_answers(path: Path) -> list[AuthorAnswer]:
    out: list[AuthorAnswer] = []
    for fid, body in _BLOCK.findall(Path(path).read_text(encoding="utf-8")):
        quote = next((ln[1:].strip() for ln in body.splitlines() if ln.startswith(">")), "")
        q = re.search(r"^Вопрос:\s*(.*)$", body, flags=re.M)
        a = re.search(r"^Ответ:[ \t]*(.*)\Z", body, flags=re.M | re.S)
        answer = " ".join(a.group(1).split()) if a else ""
        if quote and answer:
            out.append(AuthorAnswer(fid=fid, quote=quote, question=q.group(1).strip() if q else "", answer=answer))
    return out


def render_notes(answers: list[AuthorAnswer]) -> str:
    if not answers:
        return ""
    lines = ["", "", "=== Уточнения автора: ответы на вопросы предыдущего ревью. Они имеют приоритет над текстом "
             "документа там, где его уточняют, но НЕ являются текстом документа: не цитируй их в поле quote. ==="]
    for i, a in enumerate(answers, 1):
        lines.append(f"[{i}] Место: «{a.quote}»\nВопрос: {a.question}\nОтвет автора: {a.answer}")
    return "\n".join(lines)
