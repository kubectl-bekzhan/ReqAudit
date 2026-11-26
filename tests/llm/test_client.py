import asyncio
import json
import time
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from reqaudit.llm.client import LLM, PROFILES, BudgetExceeded, LLMFailure
from reqaudit.llm.pricing import cost


class Echo(BaseModel):
    word: str


class FakeMessages:
    def __init__(self, stop_reason="end_turn", delay=0.0):
        self.calls, self.stop_reason, self.delay = [], stop_reason, delay

    async def parse(self, **kw):
        start = time.monotonic()
        await asyncio.sleep(self.delay)
        self.calls.append((start, time.monotonic(), kw))
        usage = SimpleNamespace(input_tokens=100, output_tokens=50, cache_read_input_tokens=1000,
                                cache_creation_input_tokens=0)
        return SimpleNamespace(stop_reason=self.stop_reason, usage=usage, parsed_output=Echo(word="ok"))


def _llm(profile="dev", **kw):
    fake = FakeMessages(**{k: kw.pop(k) for k in list(kw) if k in ("stop_reason", "delay")})  # rest goes to LLM
    client = SimpleNamespace(beta=SimpleNamespace(messages=fake))
    return LLM(profile, client=client, **kw), fake


def test_cost_formula():
    assert cost("claude-opus-5-5", input_tokens=1_000_000, output_tokens=0) == pytest.approx(4.0)
    assert cost("claude-opus-5-5", input_tokens=0, output_tokens=1_000_000) == pytest.approx(20.0)
    assert cost("claude-haiku-5-5", input_tokens=0, output_tokens=0, cache_read_tokens=50_000) == pytest.approx(0.0005)


def test_profiles():
    assert PROFILES["final"]["inspector"].model == "claude-opus-5-5"
    assert PROFILES["dev"]["inspector"].model == "claude-haiku-5-5"
    assert set(PROFILES["dev"]) == {"classify", "inspector", "set", "critic", "ocr", "judge", "answers", "group"}


async def test_structured_returns_parsed_and_tracks_usage():
    llm, fake = _llm()
    out = await llm.structured("inspector", system="s", document="d", task="t", schema=Echo)
    assert out == Echo(word="ok")
    assert len(llm.usage) == 1 and llm.usage[0].cache_read_tokens == 1000 and llm.usage[0].stage == "inspector"
    kw = fake.calls[0][2]
    assert kw["model"] == "claude-haiku-5-5" and kw["output_format"] is Echo
    assert kw["thinking"] == {"type": "adaptive"}
    assert kw["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert "fallbacks" not in kw


async def test_opus_gets_server_side_fallback():
    llm, fake = _llm("final")
    await llm.structured("inspector", system="s", document="d", task="t", schema=Echo)
    kw = fake.calls[0][2]
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]


async def test_refusal_raises_llm_failure():
    llm, _ = _llm(stop_reason="refusal")
    with pytest.raises(LLMFailure):
        await llm.structured("inspector", system="s", document="d", task="t", schema=Echo)


async def test_budget_exceeded_on_second_call():
    llm, _ = _llm(max_cost=0.0)
    await llm.structured("inspector", system="s", document="d", task="t", schema=Echo)
    with pytest.raises(BudgetExceeded):
        await llm.structured("inspector", system="s", document="d", task="t", schema=Echo)


async def test_structured_many_runs_first_alone_then_parallel(tmp_path):
    llm, fake = _llm(delay=0.05)
    llm.trace_path = tmp_path / "t.jsonl"
    outs = await llm.structured_many("inspector", system="s", document="d", tasks=["a", "b", "c", "d"], schema=Echo)
    assert outs == [Echo(word="ok")] * 4
    first_end = min(c[1] for c in fake.calls)
    others_start = sorted(c[0] for c in fake.calls)[1:]
    assert all(s >= first_end for s in others_start)
    lines = llm.trace_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 4 and json.loads(lines[0])["stage"] == "inspector"


async def test_structured_many_keeps_failures_in_place():
    llm, fake = _llm()
    orig = fake.parse

    async def flaky(**kw):
        r = await orig(**kw)
        if kw["messages"][0]["content"][1]["text"] == "b":
            r.stop_reason = "max_tokens"
        return r

    fake.parse = flaky
    outs = await llm.structured_many("inspector", system="s", document="d", tasks=["a", "b", "c"], schema=Echo)
    assert [isinstance(o, LLMFailure) for o in outs] == [False, True, False]


async def test_truncated_json_becomes_llm_failure():
    llm, fake = _llm()

    async def broken(**kw):
        return Echo.model_validate_json('{"word": "unterminated')

    fake.parse = broken
    with pytest.raises(LLMFailure):
        await llm.structured("set", system="s", document="d", task="t", schema=Echo)


def test_large_output_stages_have_room():
    assert PROFILES["final"]["set"].max_tokens >= 20000
    assert PROFILES["dev"]["set"].max_tokens >= 20000


async def test_missing_credentials_become_llm_failure():
    class NoAuth:
        async def parse(self, **kw):
            raise TypeError("Could not resolve authentication method")

    llm = LLM("dev", client=SimpleNamespace(beta=SimpleNamespace(messages=NoAuth())))
    with pytest.raises(LLMFailure) as e:
        await llm.structured("inspector", system="s", document="d", task="t", schema=Echo)
    assert "ключ" in e.value.reason


def test_haiku_long_context_price_tier():
    assert cost("claude-haiku-5-5", input_tokens=200_000, output_tokens=0) == pytest.approx(0.10)
    assert cost("claude-haiku-5-5", input_tokens=50_000, output_tokens=0) == pytest.approx(0.005)


async def test_effort_override_applies_to_stages():
    llm, fake = _llm(effort="high")
    await llm.structured("inspector", system="s", document="d", task="t", schema=Echo)
    assert fake.calls[0][2]["output_config"] == {"effort": "high"}
    llm2, fake2 = _llm()
    await llm2.structured("inspector", system="s", document="d", task="t", schema=Echo)
    assert fake2.calls[0][2]["output_config"] == {"effort": "medium"}  # dev profile default
