"""The graph's wiring, measured: on fixed plans, a realistic well-dated plan, random plans like
it and the redraw bench's 300 tasks, no arrow runs across a node it doesn't join, and the
layout crosses fewer arrows than rows packed first-fit by date alone under the same routing:
on the realistic plan, and summed over the seeded random plans (one plan may cross more).

Each plan is laid out twice, once as drawn and once with `rows="first-fit"`, and the drawn
arrows are measured from their paths as printed: crossings (two arrows with no task in common
that meet, touching included), straight links (one horizontal run, blocker to waiter), nodes run
through, and the share of well-dated arrows (blocker due before the task) that never run
leftward.

    uv run python -m tests.test_timeline_wiring   # the numbers, as a table
"""

from __future__ import annotations

import itertools
import random
from dataclasses import replace
from datetime import date, timedelta

import pytest

from cairn.web import timeline
from cairn.web.timeline import Item, Lane, layout
from tests.bench.redraw import plan
from tests.sweep import crossings, pairwise, polyline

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


# A realistic project: three sections, chains, fan-ins into milestones, three undated tasks,
# every blocker due before what it blocks. id: (section, title, days from today, milestone,
# blockers)
PROJECT = {
    1: (0, "Kickoff meeting", -10, False, ()),
    2: (0, "Gather requirements from stakeholders", -6, False, (1,)),
    3: (0, "Write user stories", -2, False, (2,)),
    4: (0, "Sketch wireframes", 2, False, (3,)),
    5: (0, "Review wireframes with users", 7, False, (4,)),
    6: (0, "Finalise visual design", 12, False, (5,)),
    7: (0, "Accessibility audit of the design", 14, False, (6,)),
    8: (0, "Design sign-off", 18, True, (6, 7, 10)),
    9: (0, "Brand guidelines", 0, False, ()),
    10: (0, "Icon set", 9, False, (9,)),
    11: (0, "Copy deck", None, False, ()),
    12: (1, "Set up the repository", -8, False, (1,)),
    13: (1, "CI pipeline", -3, False, (12,)),
    14: (1, "Data model", 1, False, (2, 12)),
    15: (1, "API endpoints", 8, False, (14,)),
    16: (1, "Front-end scaffolding", 4, False, (13,)),
    17: (1, "Implement the screens", 20, False, (8, 16)),
    18: (1, "Integrate the API", 26, False, (15, 17)),
    19: (1, "Load testing", 32, False, (18,)),
    20: (1, "Security review", 34, False, (18,)),
    21: (1, "Fix defects", 38, False, (19, 20)),
    22: (1, "Feature freeze", 40, True, (21, 25)),
    23: (1, "Migration script", 22, False, (14,)),
    24: (1, "Developer docs", None, False, ()),
    25: (1, "Backfill production data", 30, False, (23,)),
    26: (2, "Draft the launch plan", 5, False, (3,)),
    27: (2, "Book the launch venue", 15, False, (26,)),
    28: (2, "Press release", 36, False, (27, 8)),
    29: (2, "Train the support staff", 39, False, (21,)),
    30: (2, "Beta invite list", 24, False, (26,)),
    31: (2, "Run the beta programme", 30, False, (30, 18)),
    32: (2, "Launch day", 45, True, (22, 28, 29, 31)),
    33: (2, "Retrospective", 52, False, (32,)),
    34: (2, "Thank-you notes", None, False, ()),
}


def project(extra: tuple[tuple[int, int], ...] = ()):
    """The realistic project, its marks as the page draws them, with `extra` links added."""
    lanes = [Lane(f"s-{k}", name) for k, name in enumerate(("Design", "Build", "Launch"))]
    edges = sorted({(b, t) for t, v in PROJECT.items() for b in v[4]} | set(extra))
    waits = {t for _, t in edges}
    items = [
        Item(
            t,
            f"s-{s}",
            None if d is None else day(d),
            None,
            title,
            milestone=ms,
            mark=("count" if ms else "blocked") if t in waits else None,
        )
        for t, (s, title, d, ms, _) in PROJECT.items()
    ]
    return lanes, items, edges


WORDS = ("Draft", "Review", "Build", "Test", "Ship", "Plan", "Audit", "Write", "Design", "Fix")
NOUNS = (
    "the API",
    "the docs",
    "the schema",
    "user research",
    "the launch plan",
    "the budget",
    "onboarding",
    "billing flow",
    "search",
    "the release notes",
    "metrics",
    "the beta",
)


def random_plan(seed: int):
    """A random plan like the realistic one: 25 to 40 tasks over three lanes, mostly chains of
    recent earlier tasks, one or two milestones each waiting on three to five, a few undated,
    every blocker due before what it blocks."""
    rng = random.Random(seed)
    n = rng.randint(25, 40)
    lanes = [Lane(f"s-{k}", name) for k, name in enumerate(("Design", "Build", "Launch"))]
    rows, edges, due = [], [], {}
    for t in range(1, n + 1):
        lane = max(0, min(2, (t - 1) * 3 // n + (rng.random() < 0.25) * rng.choice((-1, 1))))
        d = -14 + (t - 1) * 60 // n + rng.randint(-3, 3)
        due[t] = None if rng.random() < 0.08 else d
        rows.append([t, f"s-{lane}", d, f"{rng.choice(WORDS)} {rng.choice(NOUNS)}", False])
    for t in range(2, n + 1):
        if due[t] is None:
            continue
        near = [b for b in range(max(1, t - 6), t) if due[b] is not None and due[b] < due[t]]
        if near and rng.random() < 0.8:
            edges.append((rng.choice(near), t))
    dated = [t for t in range(n // 2, n + 1) if due[t] is not None]
    for m in rng.sample(dated, rng.randint(1, 2)):
        rows[m - 1][4] = True
        earlier = [b for b in range(1, m) if due[b] is not None and due[b] < due[m]]
        for b in rng.sample(earlier, min(len(earlier), rng.randint(3, 5))):
            if (b, m) not in edges:
                edges.append((b, m))
    waits = {t for _, t in edges}
    items = [
        Item(
            t,
            lane,
            None if due[t] is None else day(d),
            None,
            title,
            milestone=ms,
            mark=("count" if ms else "blocked") if t in waits else None,
        )
        for t, lane, d, title, ms in rows
    ]
    return lanes, items, sorted(set(edges))


def bench():
    return plan(TODAY)


PLANS = {
    "fan-in": fan_in,
    "interleaved": interleaved,
    "diamond": diamond,
    "cross-lane": cross_lane,
    "dense": dense,
    "realistic": project,
    "bench 300": bench,
}
SEEDS = range(50)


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


def leftward(graph: timeline.Graph, items: list[Item]) -> tuple[int, int]:
    """Well-dated arrows (both ends dated, the blocker due before the task) that never run
    leftward, and how many there are."""
    due = {item.id: item.due for item in items}
    kept = total = 0
    for arrow in graph.arrows:
        a, b = due[arrow.blocker], due[arrow.task]
        if a is None or b is None or a >= b:
            continue
        total += 1
        xs = [x for x, _ in polyline(arrow.d)]
        kept += all(q >= p - 0.01 for p, q in itertools.pairwise(xs))
    return kept, total


def measured(lanes, items, edges) -> dict[str, tuple[int, ...]]:
    """crossings, straight links, nodes run through and the well-dated arrows never leftward
    (of how many), first-fit and as drawn."""
    out = {}
    for rows in ("first-fit", "drawn"):
        graph = layout(lanes, items, edges, TODAY, **({"rows": rows} if rows != "drawn" else {}))
        kept, total = leftward(graph, items)
        out[rows] = (crossings(graph), straight(graph), len(run_through(graph)), kept, total)
    return out


@pytest.mark.parametrize("name", PLANS)
def test_no_arrow_runs_through_a_node(name):
    numbers = measured(*PLANS[name]())
    print(name, numbers)
    assert numbers["drawn"][2] == 0, run_through(layout(*PLANS[name](), TODAY))


def test_the_realistic_plan_crosses_fewer_than_first_fit():
    numbers = measured(*project())
    assert numbers["drawn"][0] < numbers["first-fit"][0], numbers


def test_the_seeded_random_plans_cross_fewer_than_first_fit_in_all_and_run_through_nothing():
    drawn = first_fit = 0
    for seed in SEEDS:
        numbers = measured(*random_plan(seed))
        assert numbers["drawn"][2] == 0, (seed, numbers)
        drawn, first_fit = drawn + numbers["drawn"][0], first_fit + numbers["first-fit"][0]
    assert drawn < first_fit, (drawn, first_fit)


def test_the_sweep_counts_what_every_pair_checked_counts():
    plans = [PLANS[name]() for name in PLANS if name != "bench 300"]
    plans += [random_plan(seed) for seed in range(0, 200, 10)]
    for lanes, items, edges in plans:
        for rows in ("trackfall", "first-fit"):
            graph = layout(lanes, items, edges, TODAY, rows=rows)
            assert crossings(graph) == pairwise(graph), (rows, edges)


def test_the_small_plans_cross_nothing_and_run_left_to_right():
    for name in ("fan-in", "interleaved", "diamond", "cross-lane"):
        lanes, items, edges = PLANS[name]()
        graph = layout(lanes, items, edges, TODAY)
        kept, total = leftward(graph, items)
        assert crossings(graph) == 0 and kept == total, (name, kept, total)


def test_the_realistic_plans_wires_mostly_run_left_to_right():
    lanes, items, edges = project()
    kept, total = leftward(layout(lanes, items, edges, TODAY), items)
    assert total == 41 and kept >= 30, (kept, total)


def test_a_chain_whose_dates_allow_is_one_row_of_straight_links():
    lanes, items, edges = interleaved()
    graph = layout(lanes, items, edges, TODAY)
    row = {b.id: b.y for b in graph.boxes}
    assert row[0] == row[2] == row[4] == row[6] and row[1] == row[3] == row[5] == row[7]
    assert row[0] != row[1]
    assert straight(graph) == len(edges)
    first_fit = layout(lanes, items, edges, TODAY, rows="first-fit")
    assert straight(first_fit) < len(edges)


def in_lane_waits(graph: timeline.Graph, items: list[Item], edges) -> dict[int, list[int]]:
    """Each task's in-lane blockers, both dated and the blocker due first."""
    box = {b.id: b for b in graph.boxes}
    lane = {item.id: item.lane for item in items}
    waits: dict[int, list[int]] = {}
    for b, t in edges:
        a, z = box[b].due, box[t].due
        if lane[b] == lane[t] and a is not None and z is not None and a < z:
            waits.setdefault(t, []).append(b)
    return waits


def shaped() -> list:
    return [project(), *(random_plan(seed) for seed in SEEDS)]


def test_an_in_lane_link_never_steps_up_its_lane():
    for lanes, items, edges in shaped():
        graph = layout(lanes, items, edges, TODAY)
        y = {b.id: b.y for b in graph.boxes}
        for t, blockers in in_lane_waits(graph, items, edges).items():
            assert all(y[t] >= y[b] for b in blockers), (t, blockers)


def test_a_task_waiting_on_several_in_its_lane_sits_below_them():
    lanes, items, edges = project()
    waits = in_lane_waits(layout(lanes, items, edges, TODAY), items, edges)
    several = {t for t, bs in waits.items() if len(bs) > 1}
    assert {8, 21, 32} <= several  # sign-off, fixing defects, launch day
    for lanes, items, edges in shaped():
        graph = layout(lanes, items, edges, TODAY)
        y = {b.id: b.y for b in graph.boxes}
        for t, blockers in in_lane_waits(graph, items, edges).items():
            if len(blockers) > 1:
                assert all(y[t] > y[b] for b in blockers), (t, blockers)


def test_a_chain_too_close_for_one_row_steps_down_its_lane_left_to_right():
    lanes = [Lane("s-1", "Work")]
    long = "A title long enough to run past the next task's day"
    items = [Item(n, "s-1", day(2 * n), None, f"{long} {n}") for n in range(1, 5)]
    graph = layout(lanes, items, [(1, 2), (2, 3), (3, 4)], TODAY)
    box = {b.id: b for b in graph.boxes}
    assert box[1].y < box[2].y < box[3].y < box[4].y
    assert box[1].x < box[2].x < box[3].x < box[4].x
    assert crossings(graph) == 0 and run_through(graph) == []


LONG = "A long title that runs well past the next week of days"


def beside(second: Item):
    """A long task, `second` beside it in its lane, and a task waiting on the first a week on,
    too close to continue its row. A task far off in another lane sets the scale."""
    lanes = [Lane("s-1", "Work"), Lane("s-2", "Far")]
    items = [
        Item(1, "s-1", day(0), None, LONG),
        second,
        Item(3, "s-1", day(7), None, "Waits"),
        Item(9, "s-2", day(40), None, "Far off"),
    ]
    graph = layout(lanes, items, [(1, 3)], TODAY)
    top = {band.key: band.y for band in graph.bands}
    rows = {b.id: (b.y - top[b.lane]) // timeline.PITCH for b in graph.boxes}
    return rows, graph.arrows[0].d.count("Q")


def test_a_waiting_task_takes_the_first_row_its_link_can_reach_as_an_l():
    """A short task right of the blocker's column takes the row below it: the waiting task goes
    one lower, where its link drops down the column and turns once into it."""
    rows, turns = beside(Item(2, "s-1", day(2), None, "Aside"))
    assert (rows[1], rows[2], rows[3], turns) == (0, 1, 2, 1)


def test_a_waiting_task_no_l_can_reach_takes_the_first_row_it_fits():
    """A task the same day as the blocker sits under its glyph, so no row below can take an L:
    the waiting task takes the first row below the blocker where it fits, not a lower one."""
    rows, _ = beside(Item(2, "s-1", day(0), None, "Same day"))
    assert (rows[1], rows[2], rows[3]) == (0, 1, 1)


def rows_in_lane(graph: timeline.Graph) -> dict[int, tuple[str, int]]:
    """Each node's lane and its row within the lane."""
    top = {band.key: band.y for band in graph.bands}
    return {b.id: (b.lane, (b.y - top[b.lane]) // timeline.PITCH) for b in graph.boxes}


def test_a_link_added_in_one_lane_moves_no_other_lanes_rows():
    plans = [project(), *(random_plan(seed) for seed in SEEDS)]
    for n, (lanes, items, edges) in enumerate(plans):
        before = rows_in_lane(layout(lanes, items, edges, TODAY))
        lane = {item.id: item.lane for item in items}
        due = {item.id: item.due for item in items}
        rng = random.Random(n)
        free = [
            (b, t)
            for b in due
            for t in due
            if lane[b] == lane[t] and due[b] and due[t] and due[b] < due[t] and (b, t) not in edges
        ]
        for extra in rng.sample(free, min(3, len(free))):
            more = sorted({*edges, extra})
            waits = {t for _, t in more}
            marked = [
                replace(i, mark=("count" if i.milestone else "blocked") if i.id in waits else None)
                for i in items
            ]
            after = rows_in_lane(layout(lanes, marked, more, TODAY))
            moved = {t for t in before if before[t] != after[t] and before[t][0] != lane[extra[0]]}
            assert not moved, (n, extra, moved)


def runs_down(graph: timeline.Graph):
    """(x, top, bottom, arrow) for every vertical run of every arrow."""
    for arrow in graph.arrows:
        for (px, py), (qx, qy) in itertools.pairwise(polyline(arrow.d)):
            if abs(px - qx) < 0.01 and abs(py - qy) > 0.01:
                yield px, min(py, qy), max(py, qy), arrow


RULE_CLEAR = 6  # the contract: no run down within 6 px of a rule where it is drawn
RULED_SEEDS = range(250)


def test_no_run_down_comes_within_six_pixels_of_a_milestones_rule():
    """A milestone's rule is an occupied column: no wire runs down within six pixels of it
    where it is drawn (it breaks at the rows of the tasks due its day, and along the runs out
    of their glyphs, which sit on it)."""
    plans = [project(), dense(), bench(), *(random_plan(seed) for seed in RULED_SEEDS)]
    for lanes, items, edges in plans:
        graph = layout(lanes, items, edges, TODAY)
        assert graph.rules
        drawn = [(r.x, a, b) for r in graph.rules for a, b in r.spans]
        for x, top, bottom, arrow in runs_down(graph):
            near = [
                (rx, a, b)
                for rx, a, b in drawn
                if abs(x - rx) < RULE_CLEAR and top < b and a < bottom
            ]
            assert not near, (arrow.blocker, arrow.task, x, near)


def test_a_rule_runs_down_every_lane():
    """A milestone's rule runs from the axis down through every lane, broken only where the
    arrows of the tasks due its day leave and enter: each lane shows some of it, unless a run
    out of one of those glyphs takes its place there."""
    plans = [project(), dense(), *(random_plan(seed) for seed in SEEDS)]
    for lanes, items, edges in plans:
        graph = layout(lanes, items, edges, TODAY)
        box = {b.id: b for b in graph.boxes}
        for rule in graph.rules:
            leaving = [
                (top, bottom)
                for x, top, bottom, arrow in runs_down(graph)
                if box[arrow.blocker].due is not None
                and abs(box[arrow.blocker].cx - rule.x) < RULE_CLEAR
                and abs(x - rule.x) < RULE_CLEAR
            ]
            for band in graph.bands:
                lo, hi = band.y, band.y + band.h
                shown = any(a < hi and lo < b for a, b in rule.spans)
                taken = any(a <= lo and hi <= b for a, b in leaving)
                assert shown or taken, (rule.label, band.name, rule.spans)


def gated(far: int, before: int, title: str):
    """A milestone due the day before a task that waits on a task in the lane above, and a task
    before it in its row; `far` sets the scale (the further, the fewer pixels a day)."""
    lanes = [Lane("s-1", "Top"), Lane("s-2", "Work")]
    items = [
        Item(1, "s-1", day(10), None, "Gate", milestone=True),
        Item(2, "s-1", day(0), None, "Feeds"),
        Item(3, "s-2", day(before), None, title),
        Item(4, "s-2", day(11), None, "Waits"),
        Item(5, "s-2", day(far), None, "Far"),
    ]
    graph = layout(lanes, items, [(2, 4)], TODAY)
    task = next(b for b in graph.boxes if b.id == 4)
    hook = list(runs_down(graph))[-1]
    rule = graph.rules[0]
    shown = any(a < task.y + timeline.ROW_H and task.y < b for a, b in rule.spans)
    return hook[0] - rule.x, shown, task.x - hook[0]


def test_a_hook_into_a_task_turns_six_pixels_off_a_rule_and_the_rule_stays_drawn():
    """A run down into a task that would come near a milestone's rule turns left of the rule if
    the row leaves room, else right of it if there's room to turn into the glyph; either way at
    least six pixels off, the rule drawn on past the task's row."""
    off, shown, _ = gated(65, 0, "xx")  # the row is clear left of the rule
    assert off <= -RULE_CLEAR and shown, (off, shown)
    off, shown, room = gated(55, 1, "x" * 18)  # a task in the way: right of the rule
    assert off >= RULE_CLEAR and shown and room >= 4, (off, shown, room)


def test_a_hook_with_no_room_either_side_of_a_rule_breaks_the_rule_there():
    """Where no column between the task before and the glyph keeps six pixels off the rule, the
    rule breaks across the task's row for the run, never drawn within six pixels of it."""
    off, shown, _ = gated(65, 1, "x" * 14)
    assert abs(off) < RULE_CLEAR and not shown, (off, shown)


def stranger_runs(graph: timeline.Graph) -> tuple[int, int]:
    """Pairs of arrows with no task in common that share a stretch of one run down, and of one
    run across."""
    shared = [0, 0]
    for k, horizontal in enumerate((False, True)):
        by: dict[float, list[tuple[float, float, timeline.Arrow]]] = {}
        for arrow in graph.arrows:
            for p, q in itertools.pairwise(polyline(arrow.d)):
                if horizontal and abs(p[1] - q[1]) < 0.01 and abs(p[0] - q[0]) > 0.01:
                    by.setdefault(round(p[1], 1), []).append((*sorted((p[0], q[0])), arrow))
                elif not horizontal and abs(p[0] - q[0]) < 0.01 and abs(p[1] - q[1]) > 0.01:
                    by.setdefault(round(p[0], 1), []).append((*sorted((p[1], q[1])), arrow))
        pairs = set()
        for runs in by.values():
            for (a0, a1, a), (b0, b1, b) in itertools.combinations(runs, 2):
                if {a.blocker, a.task} & {b.blocker, b.task} or min(a1, b1) - max(a0, b0) < 0.5:
                    continue
                pairs.add(frozenset(((a.blocker, a.task), (b.blocker, b.task))))
        shared[k] = len(pairs)
    return shared[0], shared[1]


@pytest.mark.parametrize("name", [name for name in PLANS if name != "bench 300"])
def test_arrows_with_no_task_in_common_share_no_run(name):
    assert stranger_runs(layout(*PLANS[name](), TODAY)) == (0, 0)


def hooks(graph: timeline.Graph) -> dict[tuple[int, bool], set[tuple[float, float]]]:
    """For each task and side (above or not), the height of the run across each of its arrows
    takes just before turning into its row, and the column of its last run down: (y, x). Late
    loops left out."""
    box = {b.id: b for b in graph.boxes}
    out: dict[tuple[int, bool], set[tuple[float, float]]] = {}
    for arrow in graph.arrows:
        cy = box[arrow.task].cy
        points = polyline(arrow.d)
        flat = [
            p[1]
            for p, q in itertools.pairwise(points)
            if abs(p[1] - q[1]) < 0.01 and abs(p[0] - q[0]) > 1
        ]
        down = [
            p[0]
            for p, q in itertools.pairwise(points)
            if abs(p[0] - q[0]) < 0.01 and abs(p[1] - q[1]) > 1
        ]
        if arrow.late or len(flat) < 2 or flat[-1] != cy or abs(flat[-2] - cy) > timeline.PITCH:
            continue
        side = (arrow.task, flat[-2] < cy)
        out.setdefault(side, set()).add((round(flat[-2], 1), round(down[-1], 1)))
    return out


def test_arrows_into_one_task_meet_in_one_harness():
    """The arrows that hook into a task from one side run along one line in the channel beside
    its row, and turn down (or up) into it along one column: one harness, not a comb."""
    plans = [project(), dense(), bench(), *(random_plan(seed) for seed in SEEDS)]
    shared = 0
    for lanes, items, edges in plans:
        for side, runs in hooks(layout(lanes, items, edges, TODAY)).items():
            assert len(runs) == 1, (side, runs)
            shared += 1
    assert shared


def test_arrows_out_of_one_task_down_one_column_leave_in_one_harness():
    """Two arrows from one task that both run down the column past the node in their way, to
    two tasks along one row, share that run: the blocker's harness, not a comb."""
    lanes = [Lane("s-1", "Top"), Lane("s-2", "Mid"), Lane("s-3", "Bottom")]
    items = [
        Item(1, "s-1", day(0), None, "Leaves"),
        Item(2, "s-2", day(0), None, "A long title in the way of the drop"),
        Item(3, "s-3", day(1), None, "Long enough to sit before both"),
        Item(4, "s-3", day(12), None, "One"),
        Item(5, "s-3", day(16), None, "Two"),
    ]
    graph = layout(lanes, items, [(1, 4), (1, 5)], TODAY)
    columns = [[x for x, *_ in runs_down(replace(graph, arrows=(a,)))] for a in graph.arrows]
    assert all(len(c) == 3 for c in columns), columns  # out of the glyph, down, into the task
    assert columns[0][1] == columns[1][1], columns


def test_runs_down_keep_clear_of_the_lane_names():
    """A lane's name, pinned at the canvas's left in its header, is never crossed by a wire:
    the tray widens so the gutter the wires go down sits right of the longest name."""
    long = "A lane whose name is long enough to be cut short"
    lanes = [Lane("s-1", "One"), Lane("s-2", long), Lane("s-3", long)]
    items = [
        Item(1, "s-1", None, None, "Undated"),
        Item(2, "s-2", day(1), None, "Dated"),
        Item(3, "s-3", day(5), None, "Later"),
        Item(4, "s-1", day(9), None, "Late one"),
        Item(5, "s-3", day(2), None, "Early one"),
    ]
    plans = [(lanes, items, [(1, 3), (4, 5), (3, 2)])]
    plans += [random_plan(seed) for seed in SEEDS]
    for lanes, items, edges in plans:
        graph = layout(lanes, items, edges, TODAY)
        for band in graph.bands:
            clear = 32 + band.name_w + 8  # the name starts by 32 px; its ground ends 8 past it
            for x, top, bottom, arrow in runs_down(graph):
                if top < band.y + timeline.HEADER_H and band.y < bottom:
                    assert x >= clear, (band.name, arrow.blocker, arrow.task, x, clear)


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


def ends(graph: timeline.Graph, blocker: int, task: int):
    arrow = next(a for a in graph.arrows if (a.blocker, a.task) == (blocker, task))
    points = polyline(arrow.d)
    return points[:2], points[-2:]


def test_a_straight_link_leaves_at_the_titles_end_and_enters_the_glyph_from_the_left():
    lanes = [Lane("s-1", "One")]
    items = [Item(1, "s-1", day(0), None, "Short"), Item(2, "s-1", day(9), None, "Next")]
    graph = layout(lanes, items, [(1, 2)], TODAY)
    a, b = graph.boxes
    (start, _), (_, end) = ends(graph, 1, 2)
    assert start == (a.x + a.w, a.cy) and end == (b.x - 2, b.cy)
    assert a.w < 100  # a short title's node is short


def test_a_link_between_rows_leaves_at_the_glyph_down_or_up_toward_its_task():
    """Leaving its glyph: down when the task waits on a lower row, up when it waits higher;
    entering the task's glyph from the left, at its centre."""
    lanes = [Lane("s-0", "Above"), Lane("s-1", "Middle"), Lane("s-2", "Below")]
    items = [
        Item(1, "s-1", day(0), None, "A rather long title for the node"),
        Item(3, "s-0", day(4), None, "Up here"),
        Item(4, "s-2", day(4), None, "Down here"),
    ]
    graph = layout(lanes, items, [(1, 3), (1, 4)], TODAY)
    box = {b.id: b for b in graph.boxes}
    a, half = box[1], timeline.GLYPH / 2
    for task, way in ((3, -1), (4, 1)):
        (start, after), (before, end) = ends(graph, 1, task)
        assert abs(start[0] - a.cx) < half and 0 < (start[1] - a.cy) * way <= half, start
        assert after[0] == start[0] and (after[1] - start[1]) * way > 0, (start, after)
        assert end == (box[task].x - 2, box[task].cy) and before[1] == end[1] < before[0] + 0
        assert before[0] < end[0], (before, end)


def test_a_tray_node_is_left_and_entered_at_its_right_end():
    lanes = [Lane("s-1", "One")]
    items = [
        Item(1, "s-1", None, None, "Undated first"),
        Item(2, "s-1", day(3), None, "Dated"),
        Item(3, "s-1", None, None, "Undated after"),
    ]
    graph = layout(lanes, items, [(1, 2), (2, 3)], TODAY)
    box = {b.id: b for b in graph.boxes}
    (start, _), _ = ends(graph, 1, 2)
    assert start == (box[1].x + box[1].w, box[1].cy), start
    _, (before, end) = ends(graph, 2, 3)
    right = box[3].x + box[3].w
    assert end[1] == box[3].cy and right <= end[0] < before[0], (before, end, right)
    assert run_through(graph) == []


def main() -> None:
    cols = ("crossings", "straight links", "through nodes")
    print(f"{'plan':<12} " + " ".join(f"{c:>18}" for c in cols) + f" {'never leftward':>22}")
    named = [(name, PLANS[name]()) for name in PLANS]
    named += [(f"random {s}", random_plan(s)) for s in SEEDS]
    totals = [0, 0]
    for name, (lanes, items, edges) in named:
        n = measured(lanes, items, edges)
        totals = [totals[0] + n["first-fit"][0], totals[1] + n["drawn"][0]]
        if name.startswith("random"):
            continue
        cells = [f"{n['first-fit'][k]:>8} → {n['drawn'][k]:<7}" for k in range(3)]
        share = f"{n['first-fit'][3]}/{n['first-fit'][4]} → {n['drawn'][3]}/{n['drawn'][4]}"
        print(f"{name:<12} " + " ".join(f"{c:>18}" for c in cells) + f" {share:>22}")
    print(f"{len(SEEDS)} random plans, crossings in all: {totals[0]} → {totals[1]}")


if __name__ == "__main__":
    main()
