"""Explicit requirement identifiers at the start of a text (FR-1, НФТ-2, ТР-10, REQ-001, 1.2.3)."""
from __future__ import annotations

import re

_LEAD = re.compile(r"^[\s*_`#>•◦▪●■‣⁃-]+")
_ID = re.compile(r"^(?:([A-ZА-ЯЁ]{1,6}[-‐–]?\d+(?:\.\d+)*)|(\d+(?:\.\d+)+)|(\d{1,3})(?=[.)]\s))(?=$|[\s.):,;*])")


def find_doc_id(text: str) -> str | None:
    m = _ID.match(_LEAD.sub("", text))
    if not m:
        return None
    return (m.group(1) or m.group(2) or m.group(3)).replace("‐", "-").replace("–", "-")
