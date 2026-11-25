"""Prompt files loader (prompts are versioned in src/reqaudit/prompts/*.md)."""
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "prompts"


@lru_cache(maxsize=None)
def load(name: str) -> str:
    return (DIR / f"{name}.md").read_text(encoding="utf-8")


def with_criteria(name: str) -> str:
    return load(name) + "\n\n" + load("criteria_ru")
