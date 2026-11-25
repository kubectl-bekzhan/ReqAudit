from pathlib import Path

from eval.mutate import MUTATIONS, make_mutants
from eval.score import GoldItem, jaccard_stability, match
from reqaudit.ingest import load
from reqaudit.models import Criterion, Finding, Severity, Source
from reqaudit.verify.grounding import locate

ROOT = Path(__file__).resolve().parents[2]
DOC = load(ROOT / "examples" / "requirements.md")
ANCHOR = "Февральский счётчик вырос на 4 000 ₸"


def _f(quote, crit):
    return Finding(criterion=crit, severity=Severity.MAJOR, quote=quote, explanation="e", question="q",
                   sources=[Source.INSPECTOR], location=locate(DOC, quote))


GOLD = [GoldItem(id="G-01", anchor=ANCHOR, criteria=[Criterion.SET_CONSISTENT], severity=Severity.CRITICAL, note="")]


def test_match_place_and_strict():
    res = match([_f("Февральский счётчик вырос", Criterion.CORRECT)], GOLD, DOC)
    assert res.recall_place == 1.0 and res.recall_strict == 1.0  # CORRECT ~ SET_CONSISTENT


def test_match_place_only_when_criterion_incompatible():
    res = match([_f("Февральский счётчик вырос", Criterion.SINGULAR)], GOLD, DOC)
    assert res.recall_place == 1.0 and res.recall_strict == 0.0


def test_no_match_elsewhere():
    res = match([_f("По умолчанию уведомление выключено", Criterion.SET_CONSISTENT)], GOLD, DOC)
    assert res.recall_place == 0.0 and res.missed_gold == ["G-01"] and len(res.unmatched_findings) == 1


def test_mutants_created_and_differ(tmp_path):
    paths = make_mutants(ROOT / "examples" / "requirements.md", tmp_path)
    original = (ROOT / "examples" / "requirements.md").read_text(encoding="utf-8")
    assert len(paths) == len(MUTATIONS) == 6
    for p in paths:
        assert p.read_text(encoding="utf-8") != original
        assert p.with_suffix(".expected.yaml").exists()


def test_stability_identical_runs():
    fs = [_f("Февральский счётчик вырос", Criterion.CORRECT)]
    assert jaccard_stability([fs, fs, fs]) == 1.0


def test_alternative_anchor_counts():
    gold = [GoldItem(id="G-01", anchor=ANCHOR, also=["Месяц определяется по дате совершения покупки в Алматы"],
                     criteria=[Criterion.SET_CONSISTENT], severity=Severity.CRITICAL)]
    res = match([_f("Месяц определяется по дате совершения покупки", Criterion.SET_CONSISTENT)], gold, DOC)
    assert res.recall_strict == 1.0


def test_table_row_anchor_expands_to_row():
    res = match([_f("Покупка 31 января в 23:58 на 4 000 ₸", Criterion.CORRECT)], GOLD, DOC)
    assert res.recall_place == 1.0


def test_related_side_of_contradiction_counts():
    f = _f("По умолчанию уведомление выключено", Criterion.SET_CONSISTENT).model_copy(
        update={"related_quote": ANCHOR, "related_location": locate(DOC, ANCHOR)})
    assert match([f], GOLD, DOC).recall_strict == 1.0
