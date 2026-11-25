"""Seeded-defect mutants of the example document. Each mutant gets an expected.yaml with the injected defect.

Usage: uv run python -m eval.mutate examples/requirements.md --out eval/mutants
Eval code may know the example document; the agent (src/) may not.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import yaml

# name -> (find, replace, expected anchor in the mutant, acceptable criteria, what was injected)
MUTATIONS: dict[str, tuple[str, str, str, list[str], str]] = {
    "contradiction": ("Итог 50 000 ₸ и один push", "Итог 50 000 ₸ и два push", "Итог 50 000 ₸ и два push",
                      ["set_consistent", "correct"], "Критерий приёмки допускает два push, а Ф-3 — максимум один."),
    "vague_word": ("Держатель активной карты KZT задаёт", "Держатель активной карты KZT быстро и удобно задаёт",
                   "быстро и удобно задаёт", ["unambiguous", "verifiable"], "Вставлены размытые слова."),
    "deleted_ac": ("| Расходы 19 900 ₸, порог 20 000 ₸ | Перевести 500 ₸ | Счётчик показывает 19 900 ₸ |\n", "",
                   "Переводы и снятие наличных исключаются", ["traceable", "set_validatable", "set_complete", "complete"],
                   "Удалён единственный критерий приёмки для исключения переводов."),
    "unit_change": ("сумму покупки в тиынах", "сумму покупки в копейках", "сумму покупки в копейках",
                    ["set_consistent", "correct", "unambiguous", "conforming"], "Единица измерения не соответствует валюте KZT."),
    "range_incl": ("от 1 000 до 1 000 000 ₸ включительно", "от 1 000 до 1 000 000 ₸", "от 1 000 до 1 000 000 ₸",
                   ["unambiguous", "verifiable"], "Убрано указание на включение границ."),
    "duplicate": ("* **Ф-4.**", "* **Ф-5.** Держатель карты задаёт порог от 5 000 до 500 000 ₸ включительно.\n* **Ф-4.**",
                  "Держатель карты задаёт порог от 5 000 до 500 000 ₸ включительно",
                  ["set_consistent", "correct", "necessary"], "Добавлено дублирующее требование с другим диапазоном."),
}


def make_mutants(src: Path, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    text = src.read_text(encoding="utf-8")
    paths = []
    for name, (find, repl, anchor, criteria, note) in MUTATIONS.items():
        if text.count(find) != 1:
            raise ValueError(f"mutation {name}: pattern must occur exactly once")
        mutated = text.replace(find, repl)
        p = out / f"{name}.md"
        p.write_text(mutated, encoding="utf-8")
        expected = [{"id": f"M-{name}", "anchor": anchor, "criteria": criteria, "severity": "major", "note": note}]
        p.with_suffix(".expected.yaml").write_text(yaml.safe_dump(expected, allow_unicode=True), encoding="utf-8")
        paths.append(p)
    return paths


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--out", type=Path, default=Path("eval/mutants"))
    a = ap.parse_args()
    for p in make_mutants(a.src, a.out):
        print(p)
