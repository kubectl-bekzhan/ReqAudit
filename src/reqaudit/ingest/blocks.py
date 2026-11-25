"""Line-based markdown parser: normalized text -> Blocks with section paths and exact offsets."""
from __future__ import annotations

import re

from reqaudit.models import Block, BlockKind, Location

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_LIST = re.compile(r"^\s{0,3}(?:[*+-]|\d{1,3}[.)])\s+(.*)$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_HRULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_SEPARATOR_CELL = re.compile(r"^:?-{1,}:?$")
_BULLET_GLYPHS = re.compile(r"^[•◦▪▫●○■□‣⁃]\s*")


def clean_inline(s: str) -> str:
    """Strip emphasis markers and collapse whitespace (for headings and section names)."""
    s = re.sub(r"(\*\*|__|\*|_|`)", "", s)
    return re.sub(r"\s+", " ", s).strip()


def split_row(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [c.strip() for c in inner.split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(_SEPARATOR_CELL.match(c.replace(" ", "")) for c in cells if c) and any(cells)


def parse_markdown(text: str, *, page_of_line: dict[int, int] | None = None) -> list[Block]:
    lines = text.split("\n")
    offsets, pos = [], 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln) + 1

    blocks: list[Block] = []
    path: list[tuple[int, str]] = []  # (level, title)

    def add(kind: BlockKind, body: str, start: int, end: int, header: list[str] | None = None) -> None:
        loc = Location(
            section_path=[t for _, t in path],
            line_start=start + 1,
            line_end=end + 1,
            page=(page_of_line or {}).get(start),
            char_start=offsets[start],
            char_end=offsets[end] + len(lines[end]),
        )
        blocks.append(Block(id=f"B-{len(blocks) + 1:03d}", kind=kind, text=body, location=loc, table_header=header))

    i, n = 0, len(lines)
    header: list[str] | None = None
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped or _HRULE.match(line):
            header = None if not stripped.startswith("|") else header
            i += 1
            continue
        if m := _HEADING.match(line):
            level, title = len(m.group(1)), clean_inline(m.group(2))
            while path and path[-1][0] >= level:
                path.pop()
            add(BlockKind.HEADING, title, i, i)
            path.append((level, title))
            header = None
            i += 1
            continue
        if _FENCE.match(line):
            j = i + 1
            while j < n and not _FENCE.match(lines[j]):
                j += 1
            end = min(j, n - 1)
            add(BlockKind.CODE, "\n".join(lines[i + 1:j]).strip(), i, end)
            i = end + 1
            continue
        if stripped.startswith("|"):
            cells = split_row(stripped)
            if _is_separator(cells):
                i += 1
                continue
            if header is None:
                header = cells  # header row is metadata of the following rows, not a block itself
            else:
                add(BlockKind.TABLE_ROW, " | ".join(cells), i, i, header)
            i += 1
            continue
        header = None
        if m := _LIST.match(line):
            body, j = [_BULLET_GLYPHS.sub("", m.group(1).strip())], i + 1
            while j < n and lines[j].strip() and lines[j].startswith(("  ", "\t")) and not _LIST.match(lines[j]):
                body.append(lines[j].strip())
                j += 1
            add(BlockKind.LIST_ITEM, " ".join(body), i, j - 1)
            i = j
            continue
        body, j = [stripped], i + 1
        while j < n:
            nxt = lines[j]
            if (not nxt.strip() or _HEADING.match(nxt) or _LIST.match(nxt) or _FENCE.match(nxt)
                    or nxt.strip().startswith("|") or _HRULE.match(nxt)):
                break
            body.append(nxt.strip())
            j += 1
        add(BlockKind.PARAGRAPH, " ".join(body), i, j - 1)
        i = j
    return blocks
