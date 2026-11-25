"""Span overlap on character offsets (not lines: one line can hold several distinct defects)."""
from reqaudit.models import Location

MIN_SHARE = 0.5


def overlap(a: Location, b: Location) -> bool:
    inter = min(a.char_end, b.char_end) - max(a.char_start, b.char_start)
    shorter = max(1, min(a.char_end - a.char_start, b.char_end - b.char_start))
    return inter > 0 and inter >= MIN_SHARE * shorter
