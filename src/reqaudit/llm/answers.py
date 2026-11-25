"""'Учёт ответов' pass: is each author's answer closing its defect, and what is the revised requirement text."""
from __future__ import annotations

from reqaudit.llm import prompts
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.schemas import AnswersOut
from reqaudit.models import AnswerOutcome, AuthorAnswer, Document
from reqaudit.verify.grounding import locate


def _task(answers: list[AuthorAnswer]) -> str:
    lines = ["Ответы автора на вопросы ревью:"]
    for i, a in enumerate(answers, 1):
        lines.append(f"[{i}] Место в документе: «{a.quote}»\nВопрос: {a.question}\nОтвет: {a.answer}\n")
    return "\n".join(lines)


async def assess(doc: Document, answers: list[AuthorAnswer], llm) -> list[AnswerOutcome]:
    if not answers:
        return []
    try:
        res = await llm.structured("answers", system=prompts.load("answers"), document=doc.text,
                                   task=_task(answers), schema=AnswersOut)
        by_idx = {it.idx: it for it in res.items}
    except LLMFailure:
        by_idx = {}
    out = []
    for i, a in enumerate(answers, 1):
        it = by_idx.get(i)
        out.append(AnswerOutcome(question=a.question, answer=a.answer, quote=a.quote,
                                 status=it.status if it else "open",
                                 revised_requirement=it.revised_requirement if it else None,
                                 new_question=it.new_question if it else None, location=locate(doc, a.quote)))
    return out
