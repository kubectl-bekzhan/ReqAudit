"""Shared test doubles. FakeLLM mimics reqaudit.llm.client.LLM without network access."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from reqaudit.llm.client import LLMFailure


class FakeLLM:
    """responders: schema class name -> object | callable(task: str, stage: str) -> object | Exception."""

    def __init__(self, responders: dict[str, Any] | None = None):
        self.responders = responders or {}
        self.calls: list[dict] = []
        self.usage: list = []
        self.trace_path = None
        self.profile = "dev"

    def models(self) -> dict[str, str]:
        return {"classify": "fake"}

    def spent(self) -> float:
        return 0.0

    async def structured(self, stage: str, *, system: str, document: str, task: str, schema: type) -> Any:
        self.calls.append({"stage": stage, "system": system, "task": task, "schema": schema.__name__,
                           "document": document})
        resp = self.responders.get(schema.__name__)
        if resp is None:
            raise LLMFailure(stage, f"no fake responder for {schema.__name__}")
        out = resp(task, stage) if callable(resp) else resp
        if isinstance(out, BaseException):
            raise out
        return out

    async def structured_many(self, stage: str, *, system: str, document: str, tasks: list[str], schema: type):
        out = []
        for t in tasks:
            try:
                out.append(await self.structured(stage, system=system, document=document, task=t, schema=schema))
            except LLMFailure as e:
                out.append(e)
        return out

    async def text(self, stage: str, *, system: str, content: list[dict]) -> str:
        resp = self.responders.get("text", "")
        return resp(content, stage) if callable(resp) else resp


@pytest.fixture(autouse=True)
def _no_network(request, monkeypatch):
    """Non-live tests must never reach the real API (the developer's .env holds a real key)."""
    if request.node.get_closest_marker("live"):
        return

    def _blocked(self):
        if self._client is not None:  # an injected fake client is fine
            return self._client
        raise AssertionError("real Anthropic client requested in a non-live test; inject a FakeLLM")

    monkeypatch.setattr("reqaudit.llm.client.LLM.client", property(_blocked))
    monkeypatch.setattr("reqaudit.pipeline.LLM", lambda profile, **kw: FakeLLM())  # accepts max_cost, effort


@pytest.fixture
def fake_llm_factory() -> Callable[..., FakeLLM]:
    return FakeLLM
