"""The graph's geometry, alone: no two boxes overlap, the snap's round trip, every arrow once
and inside the canvas, lateness exactly, the scale it picks, and the edges of the calendar.

Workloads are seeded `random` loops in plain pytest, so a failure names its seed."""

from __future__ import annotations

import ast
import itertools
import random
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from cairn.web import timeline
from cairn.web.timeline import Item, Lane, layout

TODAY = date(2026, 12, 3)


def workload(seed: int, n: int = 300, lanes: int = 3, edges: int = 150):
    rng = random.Random(seed)
    lane_list = [Lane(f"s-{k}", f"Section {k}") for k in range(lanes)]
    items = []
    for i in range(1, n + 1):
        due = None if i % 6 == 0 else TODAY + timedelta(days=rng.randint(-14, 70))
        time = rng.choice([None, "09:00", "17:30"]) if due else None
        items.append(
            Item(
                i,
                f"s-{rng.randrange(lanes)}",
                due,
                time,
                f"Task number {i} " * rng.randint(1, 3),
                milestone=i % 50 == 0,
                done=rng.random() < 0.15,
            )
        )
    pairs = set()
    while len(pairs) < edges:
        a, b = rng.sample(range(1, n + 1), 2)
        pairs.add((a, b))
    return lane_list, items, sorted(pairs)


def numbers(d: str) -> list[float]:
    found = re.findall(r"-?\d+(?:\.\d+)?(?:e[-+]?\d+)?", d)
    assert found, d
    return [float(n) for n in found]


def assert_inside(graph: timeline.Graph) -> None:
    for arrow in graph.arrows:
        values = numbers(arrow.d)
        for x, y in zip(values[::2], values[1::2], strict=True):
            assert 0 <= x <= graph.width and 0 <= y <= graph.height, (arrow, x, y)


@pytest.mark.parametrize("seed", range(20))
def test_no_two_boxes_overlap(seed):
    for rows in ("wired", "first-fit"):
        graph = layout(*workload(seed), TODAY, rows=rows)
        by_row: dict[int, list[timeline.Box]] = {}
        for box in graph.boxes:
            by_row.setdefault(box.y, []).append(box)
        for row in by_row.values():
            row.sort(key=lambda b: b.x)
            assert all(q.x - (p.x + p.w) >= timeline.GAP for p, q in itertools.pairwise(row))
        ys = sorted(by_row)
        assert all(q - p >= timeline.ROW_H for p, q in itertools.pairwise(ys))
        for box in graph.boxes:
            if box.due is None:
                assert box.x + box.w <= graph.scale.x0
            else:
                assert box.x >= graph.scale.x0 - timeline.GLYPH
        assert len(graph.boxes) == 300


@pytest.mark.parametrize("seed", range(5))
def test_the_snap_round_trips(seed):
    """A node sits at the centre of its day's column, so the client's floor lands on it from
    anywhere in that column, across the span and past both ends; x grows with the day."""
    graph = layout(*workload(seed), TODAY)
    scale = graph.scale
    last = None
    for i in range(-3, scale.days + 3):
        day = scale.day0 + timedelta(days=i)
        x = scale.x(day)
        assert last is None or x > last
        last = x
        assert scale.day(x) == day
        assert scale.day(x - scale.ppd / 2 + 0.01) == day
        assert scale.day(x + scale.ppd / 2 - 0.01) == day
    for box in graph.boxes:
        if box.due:
            assert scale.day(box.cx) == box.due


@pytest.mark.parametrize("seed", range(20))
def test_every_arrow_once_inside_the_canvas_and_late_exactly(seed):
    lanes, items, edges = workload(seed)
    drawn = {i.id for i in items}
    graph = layout(lanes, items, [*edges, *edges[:10], (1, 1), (1, 9999), (9999, 2)], TODAY)
    assert {(a.blocker, a.task) for a in graph.arrows} == {e for e in edges if set(e) <= drawn}
    assert len(graph.arrows) == len({(a.blocker, a.task) for a in graph.arrows})
    item = {i.id: i for i in items}
    for arrow in graph.arrows:
        b, t = item[arrow.blocker], item[arrow.task]
        later = bool(
            b.due
            and t.due
            and (b.due > t.due or (b.due == t.due and b.time and t.time and b.time > t.time))
        )
        assert arrow.late == (later and not b.done), arrow
    assert any(a.late for a in graph.arrows)
    assert_inside(graph)


def test_same_day_lateness_reads_the_times_only_when_both_have_one():
    lanes = [Lane("s-1", "One")]

    def late(blocker_time, task_time, done=False) -> bool:
        items = [
            Item(1, "s-1", TODAY, blocker_time, "Blocker", done=done),
            Item(2, "s-1", TODAY, task_time, "Waiter"),
        ]
        (arrow,) = layout(lanes, items, [(1, 2)], TODAY).arrows
        return arrow.late

    assert late("17:00", "09:00")
    assert not late("09:00", "17:00")
    assert not late("09:00", "09:00")
    assert not late("17:00", None) and not late(None, "09:00") and not late(None, None)
    assert not late("17:00", "09:00", done=True)


def test_arrows_touching_the_tray_enter_its_nodes_at_their_right_end():
    """Into a tray node, out of one, and tray to tray: each ends at the tray node's right end
    or the waiting glyph's left, never late, and inside the canvas."""
    lanes = [Lane("s-1", "One"), Lane("s-2", "Two")]
    items = [
        Item(1, "s-1", None, None, "Undated one"),
        Item(2, "s-2", None, None, "Undated two"),
        Item(3, "s-1", TODAY + timedelta(days=5), None, "Dated"),
        Item(4, "s-2", TODAY - timedelta(days=2), None, "Earlier"),
    ]
    graph = layout(lanes, items, [(1, 2), (3, 1), (2, 4), (4, 3)], TODAY)
    box = {b.id: b for b in graph.boxes}
    ends = {(a.blocker, a.task): numbers(a.d)[-2:] for a in graph.arrows}
    assert ends[(3, 1)] == [box[1].x + box[1].w + 2, box[1].cy]
    assert ends[(1, 2)] == [box[2].x + box[2].w + 2, box[2].cy]
    assert ends[(2, 4)][1] == box[4].cy and ends[(2, 4)][0] < box[4].cx
    assert not any(a.late for a in graph.arrows)
    assert_inside(graph)


def test_boxes_come_lane_by_lane_the_tray_first_then_by_date():
    lanes = [Lane("s-b", "B"), Lane("s-a", "A")]
    items = [
        Item(1, "s-a", TODAY + timedelta(days=3), None, "a later"),
        Item(2, "s-b", TODAY + timedelta(days=9), None, "b latest"),
        Item(3, "s-a", None, None, "a undated"),
        Item(4, "s-b", TODAY, None, "b today"),
        Item(5, "s-a", TODAY, None, "a today"),
        Item(6, "s-b", None, None, "b undated"),
    ]
    graph = layout(lanes, items, [], TODAY)
    assert [b.id for b in graph.boxes] == [6, 4, 2, 3, 5, 1]
    assert [b.lane for b in graph.boxes] == ["s-b"] * 3 + ["s-a"] * 3
    assert [band.key for band in graph.bands] == ["s-b", "s-a"]


def test_deterministic():
    lanes, items, edges = workload(7)
    assert layout(lanes, items, edges, TODAY) == layout(lanes, items, reversed(edges), TODAY)


@pytest.mark.parametrize(
    ("span", "ppd", "unit", "width"),
    [
        (14, 64, "day", 1344),
        (90, 12, "week", 1452),
        (365, 8, "month", 3288),
        (1095, 8, "month", None),
    ],
)
def test_the_scale_fits_a_span(span, ppd, unit, width):
    scale = timeline.scale_for([TODAY + timedelta(days=span - 1)], TODAY)
    assert (scale.ppd, scale.unit) == (ppd, unit)
    if width:
        assert scale.x0 + scale.days * scale.ppd == width


def test_an_empty_project_one_task_and_every_task_undated():
    empty = layout([Lane("s-none", "No section")], [], [], TODAY)
    assert empty.boxes == () and empty.arrows == ()
    assert [b.h for b in empty.bands] == [timeline.HEADER_H + timeline.PITCH]
    assert empty.scale.day(empty.today_x) == TODAY
    one = layout([Lane("s-1", "One")], [Item(1, "s-1", TODAY, None, "Only")], [], TODAY)
    assert one.scale.day(one.boxes[0].cx) == TODAY
    undated = [Item(i, "s-1", None, None, f"Undated {i}") for i in range(1, 5)]
    tray = layout([Lane("s-1", "One")], undated, [(1, 2)], TODAY)
    assert [b.y for b in tray.boxes] == sorted({b.y for b in tray.boxes})
    assert tray.bands[0].h == timeline.HEADER_H + 4 * timeline.PITCH
    assert all(b.x + b.w <= tray.scale.x0 for b in tray.boxes)


def test_today_far_outside_the_tasks_span_is_still_drawn():
    far = TODAY + timedelta(days=900)
    graph = layout([Lane("s-1", "One")], [Item(1, "s-1", far, None, "Far")], [], TODAY)
    assert graph.scale.day(graph.today_x) == TODAY
    assert graph.scale.day(graph.boxes[0].cx) == far
    assert 0 < graph.today_x < graph.boxes[0].cx < graph.width


def test_milestones_draw_rules_with_labels_cut_and_capped_and_undated_ones_none():
    lanes = [Lane("s-1", "One")]
    items = [
        Item(i, "s-1", TODAY + timedelta(days=i % 3), None, f"Milestone {i} " * 4, milestone=True)
        for i in range(1, 7)
    ]
    items.append(Item(7, "s-1", None, None, "Undated milestone", milestone=True))
    graph = layout(lanes, items, [], TODAY)
    assert {r.id for r in graph.rules} == set(range(1, 7))
    labelled = [r for r in graph.rules if r.row is not None]
    assert {r.row for r in labelled} <= {0, 1, 2} and len(labelled) == 3
    assert all(
        r.label.endswith("…") and timeline.text_w(r.label) <= timeline.LABEL_W - timeline.GAP
        for r in labelled
    )
    assert graph.axis_h == timeline.AXIS_H + timeline.LABEL_ROWS * timeline.LABEL_H
    box = {b.id: b for b in graph.boxes}
    assert box[7].due is None and box[7].x + box[7].w <= graph.scale.x0


def test_long_titles_are_cut_with_an_ellipsis():
    graph = layout([Lane("s-1", "One")], [Item(1, "s-1", TODAY, None, "x" * 80)], [], TODAY)
    (box,) = graph.boxes
    assert box.cut and box.title.endswith("…")
    assert timeline.text_w(box.title) <= timeline.TITLE_MAX
    assert timeline.text_w(box.title[:-1] + "xx…") > timeline.TITLE_MAX


def test_a_nodes_width_follows_its_title_up_to_the_cap():
    """Short titles make short nodes; titles that differ late, under about thirty characters,
    are drawn whole; the mark's room is kept after the title."""
    titles = ["X", "Usability test round one", "Usability test round two", "y" * 90]
    items = [Item(n, "s-1", TODAY + timedelta(days=n * 9), None, t) for n, t in enumerate(titles)]
    items.append(Item(9, "s-1", TODAY, None, "Usability test round one", mark="blocked"))
    graph = layout([Lane("s-1", "One")], items, [], TODAY)
    box = {b.id: b for b in graph.boxes}
    assert box[0].w == timeline.NODE_MIN
    assert not box[1].cut and not box[2].cut and box[1].title != box[2].title
    assert abs(box[1].w - box[2].w) < 4 and box[2].w < box[3].w
    assert box[3].cut and box[3].w <= timeline.TITLE_X + timeline.TITLE_MAX + timeline.END_W
    assert box[9].w == box[1].w - timeline.END_W + timeline.MARK_W and box[9].mark == "blocked"
    assert all(timeline.TITLE_X + timeline.text_w(b.title) <= b.w for b in graph.boxes)


@pytest.mark.parametrize(
    "span", [1, 2, 7, 14, 20, 30, 34, 35, 36, 40, 60, 90, 137, 182, 183, 365, 800, 3000]
)
def test_tick_labels_never_overlap(span):
    """At every scale, from 64 px a day to 8, each label drawn ends a gap before the next
    begins, by its measured width; the first tick keeps its label, and by day or by month so
    does every month's start."""
    end = TODAY + timedelta(days=span - 1)
    graph = layout([Lane("s-1", "One")], [Item(1, "s-1", end, None, "End")], [], TODAY)
    ticks, scale = graph.ticks, graph.scale
    shown = [t for t in ticks if t.label]
    assert ticks[0].label
    for p, q in itertools.pairwise(shown):
        assert p.x + 3 + timeline.text_w(p.label, timeline.TICK_SIZE) + timeline.TICK_GAP <= q.x + 3
    if scale.unit in ("day", "month"):
        for tick in ticks:
            day = scale.day(tick.x + scale.ppd / 2)
            assert tick.label or day.day != 1, (tick, day)


def test_the_day_scale_starts_at_exactly_thirty_pixels_a_day():
    """A span fitted at 30 px a day is labelled by day; at 29, by week."""
    at_30 = timeline.scale_for([TODAY + timedelta(days=34)], TODAY)
    at_29 = timeline.scale_for([TODAY + timedelta(days=35)], TODAY)
    assert (at_30.ppd, at_30.unit) == (timeline.DAY_SCALE, "day")
    assert (at_29.ppd, at_29.unit) == (timeline.DAY_SCALE - 1, "week")


@pytest.mark.parametrize("far", [date.min, date.max])
def test_the_calendars_ends_lay_out_without_raising_or_an_exponent(far):
    lanes = [Lane("s-1", "One")]
    items = [Item(1, "s-1", far, "23:59", "Far"), Item(2, "s-1", TODAY, "00:00", "Near")]
    graph = layout(lanes, items, [(1, 2), (2, 1)], TODAY)
    box = {b.id: b for b in graph.boxes}
    assert graph.scale.day(box[1].cx) == far and graph.scale.day(box[2].cx) == TODAY
    printed = [a.d for a in graph.arrows] + [timeline.fmt(graph.width), timeline.fmt(box[1].x)]
    assert not any("e" in text for text in printed), printed
    assert_inside(graph)
    assert graph.ticks and all(t.label for t in graph.ticks)


def test_the_module_imports_nothing_from_cairn():
    tree = ast.parse(Path(timeline.__file__).read_text())
    names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    allowed = {"__future__", "bisect", "collections", "collections.abc", "dataclasses", "datetime"}
    assert names <= allowed | {"itertools", "math"}, names
