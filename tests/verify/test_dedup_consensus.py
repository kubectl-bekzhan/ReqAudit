import pytest

from reqaudit.models import Criterion, Finding, Location, Severity, Source
from reqaudit.verify.consensus import annotate
from reqaudit.verify.dedup import merge
from reqaudit.verify.spans import overlap


def _loc(a: int, b: int, line: int = 5) -> Location:
    return Location(section_path=["S"], line_start=line, line_end=line, char_start=a, char_end=b)


def _f(a, b, crit=Criterion.UNAMBIGUOUS, sev=Severity.MAJOR, src=Source.INSPECTOR, rule=None, text="llm") -> Finding:
    return Finding(criterion=crit, severity=sev, quote=text, explanation=text, question="?", sources=[src],
                   rule_id=rule, location=_loc(a, b))


def test_overlap_threshold():
    assert overlap(_loc(0, 10), _loc(5, 20))
    assert not overlap(_loc(0, 10), _loc(8, 30))
    assert not overlap(_loc(0, 10), _loc(10, 20))


def test_rule_and_inspector_merge():
    out = merge([_f(10, 20, Criterion.UNAMBIGUOUS, src=Source.RULE, rule="AMB-WORD", text="rule"),
                 _f(12, 40, Criterion.VERIFIABLE, text="llm text")])
    assert len(out) == 1
    assert set(out[0].sources) == {Source.RULE, Source.INSPECTOR}
    assert out[0].rule_id == "AMB-WORD" and out[0].explanation == "llm text"


def test_highest_severity_wins_and_fids_assigned():
    out = merge([_f(0, 10, sev=Severity.MINOR), _f(0, 10, sev=Severity.CRITICAL), _f(100, 120, sev=Severity.MAJOR)])
    assert [f.severity for f in out] == [Severity.CRITICAL, Severity.MAJOR]
    assert [f.fid for f in out] == ["F-001", "F-002"]


def test_two_spans_on_one_line_stay_separate():
    assert len(merge([_f(0, 30), _f(40, 80)])) == 2


def test_different_groups_do_not_merge():
    assert len(merge([_f(0, 30, Criterion.UNAMBIGUOUS), _f(0, 30, Criterion.SINGULAR)])) == 2


def test_annotate_marks_confidence_and_drops_unstable_minor():
    a_runs = [_f(0, 30, Criterion.CORRECT), _f(2, 30, Criterion.SET_CONSISTENT), _f(0, 28, Criterion.SET_CONSISTENT)]
    b = _f(100, 130, sev=Severity.MINOR)
    c = _f(200, 240, sev=Severity.MAJOR, crit=Criterion.COMPLETE)
    kept, dropped = annotate([[a_runs[0], b, c], [a_runs[1]], [a_runs[2]]])
    by_start = {f.location.char_start: f for f in kept}
    assert len(kept) == 2
    assert by_start[0].confidence == pytest.approx(1.0)
    assert by_start[200].confidence == pytest.approx(1 / 3)
    assert len(dropped) == 1 and dropped[0].dropped_reason == "нестабильна: 1/3"


def test_annotate_single_run_full_confidence():
    kept, dropped = annotate([[_f(0, 10, sev=Severity.MINOR)]])
    assert kept[0].confidence == 1.0 and not dropped


def test_unstable_critical_is_downgraded():
    crit = _f(0, 30, sev=Severity.CRITICAL, crit=Criterion.SET_CONSISTENT)
    kept, _ = annotate([[crit], [], []])
    assert kept[0].severity == Severity.MAJOR
    kept2, _ = annotate([[crit], [crit], []])
    assert kept2[0].severity == Severity.CRITICAL


def test_two_sides_of_one_contradiction_merge():
    a = _f(0, 30, Criterion.SET_CONSISTENT).model_copy(update={"related_quote": "b", "related_location": _loc(100, 130)})
    b = _f(100, 130, Criterion.CORRECT, src=Source.INSPECTOR)  # the other side, found by another stage
    out = merge([a, b])
    assert len(out) == 1 and out[0].related_location is not None


def test_fids_are_dense_after_renumbering():
    from reqaudit.verify.dedup import renumber
    out = renumber([_f(0, 10).model_copy(update={"fid": "F-007"}), _f(50, 60).model_copy(update={"fid": "F-019"})])
    assert [f.fid for f in out] == ["F-001", "F-002"]
