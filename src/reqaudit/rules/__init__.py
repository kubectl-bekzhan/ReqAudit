"""Deterministic rules (no LLM). Each rule returns findings with exact locations and rule_id."""
from reqaudit.models import Document, Finding, Requirement
from reqaudit.rules import ambiguity, coverage, placeholders, ranges, rest_api

RULES = (ambiguity.check, placeholders.check, ranges.check, rest_api.check, coverage.check)


def run_all(doc: Document, reqs: list[Requirement]) -> list[Finding]:
    out: list[Finding] = []
    for rule in RULES:
        out.extend(rule(doc, reqs))
    return out
