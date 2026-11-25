from pathlib import Path

from reqaudit.ingest import load
from reqaudit.ingest.blocks import parse_markdown
from reqaudit.models import BlockKind

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "requirements.md"


def test_list_item_with_section_path():
    doc = load(EXAMPLE)
    f1 = [b for b in doc.blocks if b.kind == BlockKind.LIST_ITEM and b.text.startswith("**Ф-1.**")]
    assert len(f1) == 1
    assert f1[0].location.section_path[-1] == "Функциональные требования"


def test_acceptance_table_rows():
    doc = load(EXAMPLE)
    rows = [b for b in doc.blocks if b.kind == BlockKind.TABLE_ROW
            and b.location.section_path[-1] == "Критерии приемки"]
    assert len(rows) == 3
    assert all(r.table_header == ["Исходные условия", "Действие", "Ожидаемый результат"] for r in rows)


def test_locations_point_into_text():
    doc = load(EXAMPLE)
    lines = doc.text.splitlines()
    for b in doc.blocks:
        assert b.text[:10].strip("*| ") in lines[b.location.line_start - 1] or b.kind in (BlockKind.TABLE_ROW, BlockKind.CODE)
        span = doc.text[b.location.char_start:b.location.char_end]
        assert b.text.split()[0].strip("*|") in span


def test_ids_sequential_and_kinds():
    blocks = parse_markdown("# T\n\nАбзац один\nпродолжение.\n\n- пункт\n1. второй\n\n```\ncode\n```\n")
    assert [b.id for b in blocks] == ["B-001", "B-002", "B-003", "B-004", "B-005"]
    assert [b.kind for b in blocks] == [BlockKind.HEADING, BlockKind.PARAGRAPH, BlockKind.LIST_ITEM,
                                        BlockKind.LIST_ITEM, BlockKind.CODE]
    assert blocks[1].text == "Абзац один продолжение."
    assert blocks[1].location.line_start == 3 and blocks[1].location.line_end == 4


def test_separator_row_skipped_and_header_kept():
    blocks = parse_markdown("# T\n\n| a | b |\n| :--- | :--- |\n| 1 | 2 |\n")
    rows = [b for b in blocks if b.kind == BlockKind.TABLE_ROW]
    assert len(rows) == 1  # header row and separator are not blocks
    assert rows[0].table_header == ["a", "b"]
    assert rows[0].text == "1 | 2"
