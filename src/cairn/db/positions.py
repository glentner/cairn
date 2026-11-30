"""Fractional positions, for anything a person drags into order (sections, tasks).

A moved row takes the midpoint of its new neighbours, so a move writes one row instead of
renumbering everything below it. Doubles halve about fifty times before two neighbours meet;
long before that, `crowded()` says so and the caller renumbers that one list 1, 2, 3, ….
"""

from __future__ import annotations

STEP = 1.0
MIN_GAP = 1e-9


def between(above: float | None, below: float | None) -> float:
    """A position between two neighbours; either may be missing (the top or the end)."""
    if above is None and below is None:
        return STEP
    if above is None:
        return below - STEP
    if below is None:
        return above + STEP
    return (above + below) / 2


def crowded(above: float | None, below: float | None) -> bool:
    """True when the gap is too small to split again with room to spare."""
    return above is not None and below is not None and below - above < MIN_GAP
