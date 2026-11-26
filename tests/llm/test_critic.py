from pathlib import Path

from reqaudit.ingest import load
from reqaudit.llm.client import LLMFailure
from reqaudit.llm.critic import review
from reqaudit.llm.schemas import CriticItem, CriticOut
from reqaudit.models import Criterion, Finding, Location, Severity, Source

DOC = load(Path(__file__).resolve().parents[2] / "examples" / "requirements.md")


def _f(fid, src=Source.INSPECTOR, sev=Severity.MAJOR):
    return Finding(fid=fid, criterion=Criterion.COMPLETE, severity=sev, quote=f"q{fid}", explanation="e", question="?",
                   sources=[src], location=Location(section_path=["S"], line_start=1, line_end=1, char_start=0, char_end=5))


RESP = {"CriticOut": CriticOut(items=[
    CriticItem(fid="F-001", action="drop", severity=None, reason="описано в разделе данных"),
    CriticItem(fid="F-002", action="adjust", severity=Severity.CRITICAL, reason="блокирует тестирование"),
    CriticItem(fid="F-404", action="drop", severity=None, reason="нет такого"),
])}


async def test_drop_adjust_and_fail_open(fake_llm_factory):
    kept, dropped = await review(DOC, [_f("F-001"), _f("F-002"), _f("F-003")], fake_llm_factory(RESP))
    assert [f.fid for f in dropped] == ["F-001"] and dropped[0].dropped_reason == "критик: описано в разделе данных"
    by = {f.fid: f for f in kept}
    assert by["F-002"].severity == Severity.CRITICAL
    assert "F-003" in by


async def test_rule_only_findings_not_sent(fake_llm_factory):
    llm = fake_llm_factory(RESP)
    kept, _ = await review(DOC, [_f("F-001", Source.RULE), _f("F-003")], llm)
    assert "[F-001]" not in llm.calls[0]["task"] and "[F-003]" in llm.calls[0]["task"]
    assert {f.fid for f in kept} == {"F-001", "F-003"}


async def test_critic_failure_keeps_everything(fake_llm_factory):
    llm = fake_llm_factory({"CriticOut": lambda t, s: LLMFailure("critic", "boom")})
    kept, dropped = await review(DOC, [_f("F-001"), _f("F-002")], llm)
    assert len(kept) == 2 and not dropped


async def test_batches_of_40(fake_llm_factory):
    llm = fake_llm_factory({"CriticOut": CriticOut(items=[])})
    await review(DOC, [_f(f"F-{i:03d}") for i in range(1, 90)], llm)
    assert len(llm.calls) == 3


def test_critic_prompt_protects_contradiction_sides():
    from reqaudit.llm import prompts
    assert "разные стороны одного противоречия" in prompts.load("critic")


async def test_rule_backed_findings_are_never_dropped(fake_llm_factory):
    f = _f("F-001").model_copy(update={"sources": [Source.RULE, Source.INSPECTOR]})
    kept, dropped = await review(DOC, [f], fake_llm_factory(RESP))
    assert [k.fid for k in kept] == ["F-001"] and not dropped


async def test_critic_reasons_do_not_leak_preliminary_ids(fake_llm_factory):
    resp = {"CriticOut": CriticOut(items=[CriticItem(fid="F-001", action="drop", severity=None,
                                                     reason="Дубль F-002: тот же вопрос.")])}
    f1, f2 = _f("F-001"), _f("F-002").model_copy(update={"quote": "Сервис передаёт push на отправку"})
    _, dropped = await review(DOC, [f1, f2], fake_llm_factory(resp))
    assert "F-002" not in dropped[0].dropped_reason and "«Сервис передаёт push" in dropped[0].dropped_reason
