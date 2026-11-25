from pathlib import Path

import pytest
from dotenv import load_dotenv
from pydantic import BaseModel

from reqaudit.llm.client import LLM

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "requirements.md"


class Echo(BaseModel):
    word: str


@pytest.mark.live
async def test_structured_roundtrip_and_cache():
    load_dotenv()
    llm = LLM("dev")
    doc = EXAMPLE.read_text(encoding="utf-8")
    task = "Верни одно слово: название валюты, в которой задаётся порог."
    a = await llm.structured("judge", system="Отвечай кратко.", document=doc, task=task, schema=Echo)
    b = await llm.structured("judge", system="Отвечай кратко.", document=doc, task=task, schema=Echo)
    assert a.word and b.word
    assert llm.usage[1].cache_read_tokens > 0
    assert llm.spent() < 0.01
