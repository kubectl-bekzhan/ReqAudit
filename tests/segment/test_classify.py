import re
from pathlib import Path

from reqaudit.ingest.text import build_document
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.schemas import ClassifyItem, ClassifyOut
from reqaudit.models import ReqType
from reqaudit.segment import segment


def _doc(tmp_path: Path, n: int):
    paras = [f"Система должна обрабатывать операцию {i} без участия оператора в рабочее время." for i in range(n)]
    text = "# Требования\n\n" + "\n\n".join(paras) + "\n"
    return build_document(tmp_path / "x.md", text.encode(), text, "md")


def _indices(task: str) -> list[int]:
    return [int(m) for m in re.findall(r"^\[(\d+)\]", task, flags=re.M)]


def _responder(kind_of=lambda i: "requirement", summary="суть"):
    def respond(task: str, stage: str):
        return ClassifyOut(items=[ClassifyItem(idx=i, kind=kind_of(i), type=ReqType.FUNCTIONAL, summary=summary)
                                  for i in _indices(task)])
    return respond


async def test_context_dropped_and_rids_sequential(tmp_path, fake_llm_factory):
    llm = fake_llm_factory({"ClassifyOut": _responder(lambda i: "context" if i == 1 else "requirement")})
    reqs = await segment(_doc(tmp_path, 4), llm)
    assert [r.rid for r in reqs] == ["R-01", "R-02", "R-03"]
    assert all(r.type == ReqType.FUNCTIONAL for r in reqs)


async def test_quote_is_candidate_text_not_llm_output(tmp_path, fake_llm_factory):
    doc = _doc(tmp_path, 4)
    llm = fake_llm_factory({"ClassifyOut": _responder(summary="выдуманная формулировка")})
    reqs = await segment(doc, llm)
    assert reqs[0].quote == "Система должна обрабатывать операцию 0 без участия оператора в рабочее время."
    assert reqs[0].summary == "выдуманная формулировка"
    assert reqs[0].quote in doc.text


async def test_batches_of_40(tmp_path, fake_llm_factory):
    llm = fake_llm_factory({"ClassifyOut": _responder()})
    reqs = await segment(_doc(tmp_path, 500), llm)
    assert len(llm.calls) == 13
    assert len(reqs) == 500
    assert all(c["stage"] == "classify" for c in llm.calls)


async def test_missing_and_extra_indices(tmp_path, fake_llm_factory):
    def respond(task, stage):
        idx = _indices(task)
        return ClassifyOut(items=[ClassifyItem(idx=i, kind="context", type=ReqType.OTHER, summary="x")
                                  for i in idx[1:]] + [ClassifyItem(idx=999, kind="requirement",
                                                                    type=ReqType.GOAL, summary="лишний")])
    reqs = await segment(_doc(tmp_path, 3), fake_llm_factory({"ClassifyOut": respond}))
    assert len(reqs) == 1
    assert reqs[0].type == ReqType.OTHER and reqs[0].summary.startswith("Система должна обрабатывать операцию 0")


async def test_failed_batch_keeps_candidates(tmp_path, fake_llm_factory):
    llm = fake_llm_factory({"ClassifyOut": lambda t, s: LLMFailure("classify", "boom")})
    reqs = await segment(_doc(tmp_path, 3), llm)
    assert len(reqs) == 3 and all(r.type == ReqType.OTHER for r in reqs)
