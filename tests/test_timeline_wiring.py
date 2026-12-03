"""The graph's wiring, measured: on fixed plans and the redraw bench's 300 tasks, the rows the
layout chooses for the arrows cross fewer of them than rows packed by date alone, and no arrow
runs across a node it doesn't join.

Each plan is laid out twice, once as drawn and once with `rows="first-fit"`, and the drawn
arrows are measured from their paths as printed: crossings (two arrows with no task in common
that meet), straight links (one horizontal run, blocker to waiter) and nodes run through.

    uv run python -m tests.test_timeline_wiring   # the numbers, as a table
"""

from __future__ import annotations

import itertools
import re
from datetime import date, timedelta

import pytest

from cairn.web import timeline
from cairn.web.timeline import Item, Lane, layout
from tests.bench.redraw import plan

TODAY = date(2026, 12, 3)


def day(n: int) -> date:
    return TODAY + timedelta(days=n)


def fan_in():
    """Six tasks over two lanes, each blocking one milestone."""
    lanes = [Lane("s-1", "Research"), Lane("s-2", "Build")]
    items = [Item(n, f"s-{n % 2 + 1}", day(n * 2), None, f"Piece of work {n}") for n in range(1, 7)]
    items.append(Item(9, "s-1", day(16), None, "Launch", milestone=True))
    return lanes, items, [(n, 9) for n in range(1, 7)]


def interleaved():
    """Two chains in one lane whose dates alternate, so by date alone each hops rows."""
    lanes = [Lane("s-1", "Work")]
    items = [Item(n, "s-1", day(n * 2), None, f"{'AB'[n % 2]} step {n // 2 + 1}") for n in range(8)]
    edges = [(n, n + 2) for n in range(6)]
    return lanes, items, edges


def diamond():
    """One task fans out to two and back into one, beside an unrelated row."""
    lanes = [Lane("s-1", "Work")]
    items = [
        Item(1, "s-1", day(0), None, "Agree the plan"),
        Item(2, "s-1", day(4), None, "Build the left"),
        Item(3, "s-1", day(4), None, "Build the right"),
        Item(4, "s-1", day(9), None, "Join them"),
        Item(5, "s-1", day(1), None, "Something else entirely, long"),
        Item(6, "s-1", day(5), None, "Unrelated too"),
    ]
    return lanes, items, [(1, 2), (1, 3), (2, 4), (3, 4)]


def cross_lane():
    """A chain that steps down three lanes and back up, with each lane busy beside it."""
    lanes = [Lane(f"s-{k}", f"Lane {k}") for k in range(3)]
    items = [
        Item(n, f"s-{[0, 1, 2, 1, 0][n - 1]}", day(n * 5), None, f"Hop {n}") for n in range(1, 6)
    ]
    items += [Item(10 + n, f"s-{n % 3}", day(n * 3 + 1), None, f"Filler {n}") for n in range(9)]
    return lanes, items, [(n, n + 1) for n in range(1, 5)]


def dense():
    """The review's dense plan: three lanes of long titles, chains two and three apart, and
    three late loops."""
    titles = [
        "Interview the stakeholders about the onboarding flow",
        "Write up findings",
        "Draft the proposal for the steering committee",
        "Budget",
        "Prototype the new intake form with accessibility review",
        "Usability test round one",
        "Usability test round two with external participants",
        "Fix the issues found",
        "Localise strings",
        "Load test",
        "Security review of the upload path",
        "Write the release notes and the migration guide",
        "Train the support desk",
        "Announce",
        "Launch",
        "Retro",
    ]
    lanes = [Lane(f"s-{k}", name) for k, name in enumerate(("Research", "Build", "Ship"))]
    items = [
        Item(
            n,
            f"s-{n % 3}",
            None if n % 7 == 6 else day(2 * n - 4),
            None,
            title,
            milestone=title == "Launch",
        )
        for n, title in enumerate(titles)
    ]
    edges = [(i, i + 3) for i in range(0, 13, 2)] + [(i, i + 2) for i in range(1, 14, 2)]
    return lanes, items, [*edges, (14, 0), (12, 4), (10, 1)]


def bench():
    return plan(TODAY)


PLANS = {
    "fan-in": fan_in,
    "interleaved": interleaved,
    "diamond": diamond,
    "cross-lane": cross_lane,
    "dense": dense,
    "bench 300": bench,
}

Point = tuple[float, float]


def polyline(d: str) -> list[Point]:
    """A path as printed, its curves flattened."""
    points: list[Point] = []
    for op, args in re.findall(r"([MLQC])([^MLQC]*)", d):
        values = [float(v) for v in args.split()]
        pairs = list(zip(values[::2], values[1::2], strict=True))
        if op in "ML":
            points += pairs
            continue
        p0, *rest = [points[-1], *pairs]
        for k in range(1, 9):
            t = k / 8
            if op == "Q":
                (x1, y1), (x2, y2) = rest
                x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * x1 + t * t * x2
                y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * y1 + t * t * y2
            else:
                (x1, y1), (x2, y2), (x3, y3) = rest
                x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2
                x += t**3 * x3
                y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2
                y += t**3 * y3
            points.append((x, y))
    return points


def _side(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _meet(p: Point, q: Point, r: Point, s: Point) -> bool:
    """Two segments share a point (touching or overlapping included)."""
    d1, d2, d3, d4 = _side(r, s, p), _side(r, s, q), _side(p, q, r), _side(p, q, s)
    if ((d1 > 0 > d2) or (d1 < 0 < d2)) and ((d3 > 0 > d4) or (d3 < 0 < d4)):
        return True

    def on(a: Point, b: Point, c: Point, d: float) -> bool:
        return (
            abs(d) < 1e-9
            and min(a[0], b[0]) <= c[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= c[1] <= max(a[1], b[1])
        )

    return on(r, s, p, d1) or on(r, s, q, d2) or on(p, q, r, d3) or on(p, q, s, d4)


def _box(points: list[Point]) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def crossings(graph: timeline.Graph) -> int:
    """Pairs of arrows with no task in common whose paths meet."""
    drawn = [(a, polyline(a.d)) for a in graph.arrows]
    bounds = [_box(p) for _, p in drawn]
    count = 0
    for (n, (a, pa)), (m, (b, pb)) in itertools.combinations(enumerate(drawn), 2):
        if {a.blocker, a.task} & {b.blocker, b.task}:
            continue
        (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = bounds[n], bounds[m]
        if ax1 < bx0 or bx1 < ax0 or ay1 < by0 or by1 < ay0:
            continue
        if any(
            _meet(p, q, r, s) for p, q in itertools.pairwise(pa) for r, s in itertools.pairwise(pb)
        ):
            count += 1
    return count


def straight(graph: timeline.Graph) -> int:
    """Arrows drawn as one horizontal run."""
    return sum(len({round(y, 1) for _, y in polyline(a.d)}) == 1 for a in graph.arrows)


def run_through(graph: timeline.Graph) -> list[tuple[int, int, int]]:
    """(blocker, task, node) for every node an arrow runs across that it doesn't join: a
    segment inside the node's box, its edges excluded."""
    hits = []
    for arrow in graph.arrows:
        points = polyline(arrow.d)
        for box in graph.boxes:
            if box.id in (arrow.blocker, arrow.task):
                continue
            x0, y0, x1, y1 = box.x, box.y, box.x + box.w, box.y + timeline.ROW_H
            for (px, py), (qx, qy) in itertools.pairwise(points):
                if max(px, qx) <= x0 or min(px, qx) >= x1:
                    continue
                if max(py, qy) <= y0 or min(py, qy) >= y1:
                    continue
                hits.append((arrow.blocker, arrow.task, box.id))
                break
    return hits


def measured(name: str) -> dict[str, tuple[int, int, int]]:
    """crossings, straight links and nodes run through, first-fit and as drawn."""
    lanes, items, edges = PLANS[name]()
    out = {}
    for rows in ("first-fit", "wired"):
        graph = layout(lanes, items, edges, TODAY, rows=rows)
        out[rows] = (crossings(graph), straight(graph), len(run_through(graph)))
    return out


@pytest.mark.parametrize("name", PLANS)
def test_the_wiring_crosses_no_more_than_first_fit_and_runs_through_no_node(name):
    numbers = measured(name)
    print(name, numbers)
    assert numbers["wired"][0] <= numbers["first-fit"][0], numbers
    assert numbers["wired"][2] == 0, run_through(layout(*PLANS[name](), TODAY))


def test_a_chain_whose_dates_allow_is_one_row_of_straight_links():
    lanes, items, edges = interleaved()
    graph = layout(lanes, items, edges, TODAY)
    row = {b.id: b.y for b in graph.boxes}
    assert row[0] == row[2] == row[4] == row[6] and row[1] == row[3] == row[5] == row[7]
    assert row[0] != row[1]
    assert straight(graph) == len(edges)
    first_fit = layout(lanes, items, edges, TODAY, rows="first-fit")
    assert straight(first_fit) < len(edges)


def test_the_fan_in_and_the_cross_lane_chain_cross_nothing():
    for plan_ in (fan_in, cross_lane, diamond):
        assert crossings(layout(*plan_(), TODAY)) == 0, plan_.__name__


def test_rows_are_ordered_toward_what_they_join():
    """A lane's row whose arrows go to the lane below sits below the row whose arrows go up."""
    lanes = [Lane("s-0", "Above"), Lane("s-1", "Middle"), Lane("s-2", "Below")]
    items = [
        Item(1, "s-1", day(0), None, "Goes down"),
        Item(2, "s-1", day(0), None, "Goes up"),
        Item(3, "s-0", day(6), None, "Up here"),
        Item(4, "s-2", day(6), None, "Down here"),
    ]
    graph = layout(lanes, items, [(1, 4), (2, 3)], TODAY)
    box = {b.id: b for b in graph.boxes}
    assert box[2].y < box[1].y
    assert crossings(graph) == 0
    first_fit = layout(lanes, items, [(1, 4), (2, 3)], TODAY, rows="first-fit")
    assert crossings(first_fit) == 1


def test_late_loops_into_one_lane_take_separate_tracks():
    """Two late loops along the same channel run at different heights, and neither through a
    node, so neither strikes an overdue date."""
    lanes = [Lane("s-1", "One"), Lane("s-2", "Two")]
    items = [
        Item(1, "s-1", day(-12), None, "Waits a"),
        Item(2, "s-1", day(-2), None, "Waits b"),
        Item(3, "s-2", day(20), None, "Late blocker a"),
        Item(4, "s-2", day(30), None, "Late blocker b"),
    ]
    graph = layout(lanes, items, [(3, 1), (4, 2)], TODAY)
    assert all(a.late for a in graph.arrows)
    box = {b.id: b for b in graph.boxes}
    assert box[1].y == box[2].y and box[3].y == box[4].y  # one row each: one channel between
    runs = []  # each arrow's runs between rows: its stubs, at its nodes' centres, left out
    for arrow in graph.arrows:
        points = polyline(arrow.d)
        ends = {points[0][1], points[-1][1]}
        flat = {round(p[1], 1) for p, q in itertools.pairwise(points) if abs(p[1] - q[1]) < 0.01}
        runs.append(flat - ends)
    assert all(runs) and not runs[0] & runs[1], runs
    rows = [(b.y, b.y + timeline.ROW_H) for b in graph.boxes]
    assert not any(top < y < bottom for y in runs[0] | runs[1] for top, bottom in rows)
    assert run_through(graph) == []


def test_arrows_leave_at_the_titles_end_and_enter_at_the_glyph():
    lanes = [Lane("s-1", "One")]
    items = [Item(1, "s-1", day(0), None, "Short"), Item(2, "s-1", day(9), None, "Next")]
    graph = layout(lanes, items, [(1, 2)], TODAY)
    a, b = graph.boxes
    (start, end) = (polyline(graph.arrows[0].d)[k] for k in (0, -1))
    assert start == (a.x + a.w, a.cy) and end == (b.x - 2, b.cy)
    assert a.w < 100  # a short title's node is short


def main() -> None:
    print(f"{'plan':<12} {'crossings':>18} {'straight links':>18} {'through nodes':>18}")
    for name in PLANS:
        n = measured(name)
        cells = [f"{n['first-fit'][k]:>8} → {n['wired'][k]:<7}" for k in range(3)]
        print(f"{name:<12} " + " ".join(f"{c:>18}" for c in cells))


if __name__ == "__main__":
    main()
