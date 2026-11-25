"""Shared helpers for deterministic rules."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

from reqaudit.models import Block, Criterion, Document, Finding, Location, Requirement, Severity, Source

WORD = r"[\wЁё]"


@lru_cache(maxsize=1)
def lexicon() -> dict:
    return yaml.safe_load((Path(__file__).parent / "lexicon_ru.yaml").read_text(encoding="utf-8"))


def word_regex(pattern: str) -> re.Pattern:
    return re.compile(rf"(?<!{WORD})(?:{pattern})(?!{WORD})", re.IGNORECASE)


def span_location(doc: Document, start: int, end: int) -> Location:
    block = None
    for b in doc.blocks:
        if b.location.char_start <= start:
            block = b
        else:
            break
    return Location(section_path=block.location.section_path if block else [],
                    line_start=doc.text.count("\n", 0, start) + 1, line_end=doc.text.count("\n", 0, max(start, end - 1)) + 1,
                    page=block.location.page if block else None, char_start=start, char_end=end)


def rids_for(loc: Location, reqs: list[Requirement]) -> list[str]:
    return [r.rid for r in reqs
            if r.location.char_start <= loc.char_start < r.location.char_end
            or loc.char_start <= r.location.char_start < loc.char_end]


def make(rule_id: str, quote: str, loc: Location, reqs: list[Requirement], **fmt) -> Finding:
    t = lexicon()["templates"][rule_id]
    fmt.setdefault("match", quote)
    return Finding(criterion=Criterion(t["criterion"]), severity=Severity(t["severity"]), quote=quote,
                   explanation=t["explanation"].format(**fmt), question=t["question"].format(**fmt),
                   sources=[Source.RULE], rule_id=rule_id, location=loc, rids=rids_for(loc, reqs))


def block_finding(rule_id: str, quote: str, block: Block, reqs: list[Requirement], **fmt) -> Finding:
    return make(rule_id, quote, block.location, reqs, **fmt)
