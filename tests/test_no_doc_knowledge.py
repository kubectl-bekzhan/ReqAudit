"""Anti-goal guard: the agent must not know the example document in advance."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "reqaudit"
FORBIDDEN = ["Ф-1", "Ф-2", "Ф-3", "Ф-4", "push", "тиын", "порог", "Алматы", "AlertsController", "saveLimit",
             "48 500", "31 января", "KZT", "₸"]


def test_source_has_no_example_specific_knowledge():
    offenders = []
    for path in SRC.rglob("*"):
        if path.suffix not in {".py", ".md", ".yaml", ".j2"}:
            continue
        text = path.read_text(encoding="utf-8")
        for word in FORBIDDEN:
            if re.search(re.escape(word), text, flags=re.IGNORECASE):
                offenders.append(f"{path.relative_to(SRC)}: {word}")
    assert not offenders, offenders


def test_gold_never_imported_from_src():
    for path in SRC.rglob("*.py"):
        assert "eval" not in re.findall(r"^\s*(?:from|import)\s+(\w+)", path.read_text(encoding="utf-8"), flags=re.M)
