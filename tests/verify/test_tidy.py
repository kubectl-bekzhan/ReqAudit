from reqaudit.models import Criterion, Finding, Location, Severity, Source
from reqaudit.verify.tidy import tidy


def _loc(a, b):
    return Location(section_path=["S"], line_start=1, line_end=1, char_start=a, char_end=b)


def _f(**kw):
    base = dict(fid="F-001", criterion=Criterion.SET_CONSISTENT, severity=Severity.MAJOR, quote="q", explanation="e",
                question="?", sources=[Source.INSPECTOR], location=_loc(0, 30))
    base.update(kw)
    return Finding(**base)


def test_related_side_equal_to_primary_is_removed():
    f = tidy([_f(related_quote="q", related_location=_loc(2, 28))])[0]
    assert f.related_quote is None and f.related_location is None


def test_duplicate_extra_places_are_removed():
    f = tidy([_f(extra_quotes=["a", "a again", "b", "same as primary"],
                 extra_locations=[_loc(100, 130), _loc(101, 129), _loc(200, 230), _loc(0, 30)])])[0]
    assert f.extra_quotes == ["a", "b"] and len(f.extra_locations) == 2
