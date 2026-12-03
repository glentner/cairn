"""Crossings among a graph's arrows, read from their paths as printed: the wiring tests' count.

Two arrows cross when they have no task in common and their paths meet, touching included,
each curve flattened in eight steps. `pairwise` checks every pair of arrows and is the
reference; `crossings` finds the same pairs with one sweep across x, fast enough for the
redraw bench's 300 tasks. The layout itself counts nothing.
"""

from __future__ import annotations

import bisect
import itertools
import re
from collections import defaultdict

from cairn.web import timeline

Point = tuple[float, float]


def _flatten(p0: Point, op: str, rest: list[Point]) -> list[Point]:
    """The points along a curve after `p0`, eight steps."""
    points = []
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


def _ops(d: str):
    for op, args in re.findall(r"([MLQC])([^MLQC]*)", d):
        values = [float(v) for v in args.split()]
        yield op, list(zip(values[::2], values[1::2], strict=True))


def polyline(d: str) -> list[Point]:
    """A path as printed, its curves flattened."""
    points: list[Point] = []
    for op, pairs in _ops(d):
        if op in "ML":
            points += pairs
        else:
            points += _flatten(points[-1], op, pairs)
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


def pairwise(graph: timeline.Graph) -> int:
    """Pairs of arrows with no task in common whose paths meet, every pair checked."""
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


def crossings(graph: timeline.Graph) -> int:
    """`pairwise`'s count by one sweep across x. A path's straight runs go across or down; its
    curves (and any slanted run) are short pieces, each in a small box. The sweep finds each
    run down meeting a run across, and each piece's box meeting a run or another piece's box,
    that meeting then checked on the piece itself; runs on one line meet by their extents."""
    across: list[tuple[float, float, float, int]] = []  # y, x1, x2, arrow
    down: list[tuple[float, float, float, int]] = []  # x, y1, y2, arrow
    curves: list[tuple[tuple[float, float, float, float], list[Point], int]] = []
    for k, arrow in enumerate(graph.arrows):
        at: Point = (0.0, 0.0)
        for op, pairs in _ops(arrow.d):
            if op == "M":
                at = pairs[-1]
                continue
            if op == "L":
                for p in pairs:
                    (x1, y1), (x2, y2) = at, p
                    if y1 == y2 and x1 != x2:
                        across.append((y1, min(x1, x2), max(x1, x2), k))
                    elif x1 == x2 and y1 != y2:
                        down.append((x1, min(y1, y2), max(y1, y2), k))
                    elif (x1, y1) != (x2, y2):
                        curves.append((_box([at, p]), [at, p], k))
                    at = p
                continue
            curve = [at, *_flatten(at, op, pairs)]
            curves.append((_box(curve), curve, k))
            at = curve[-1]
    ends = [(a.blocker, a.task) for a in graph.arrows]
    touching: dict[int, set[int]] = defaultdict(set)
    for k, (a, b) in enumerate(ends):
        touching[a].add(k)
        touching[b].add(k)
    kin = [touching[a] | touching[b] for a, b in ends]  # itself, and arrows sharing a task
    met: list[set[int]] = [set() for _ in ends]

    def apart(i: int, j: int) -> bool:  # two arrows whose meeting counts, not yet counted
        return j not in kin[i] and j not in met[i] and i not in met[j]

    def curve_meets(curve: list[Point], p: Point, q: Point) -> bool:  # p to q across or down
        lo_x, hi_x = sorted((p[0], q[0]))
        lo_y, hi_y = sorted((p[1], q[1]))
        return any(
            min(a[0], b[0]) <= hi_x
            and lo_x <= max(a[0], b[0])
            and min(a[1], b[1]) <= hi_y
            and lo_y <= max(a[1], b[1])
            and _meet(a, b, p, q)
            for a, b in itertools.pairwise(curve)
        )

    # Events at one x: runs across and pieces open, then runs down, then they close, so
    # whatever only touches at that x is found.
    events: list[tuple[float, int, int]] = []
    for n, (_, x1, x2, _) in enumerate(across):
        events += [(x1, 0, n), (x2, 3, n)]
    for n, (box, _, _) in enumerate(curves):
        events += [(box[0], 1, n), (box[2], 4, n)]
    events += [(x, 2, n) for n, (x, _, _, _) in enumerate(down)]
    events.sort()
    live: list[tuple[float, int]] = []  # runs across open, by height: (y, which)
    owner: list[int] = []  # the arrow of each, in the same order
    tall = max((box[3] - box[1] for box, _, _ in curves), default=0.0)
    open_: list[tuple[float, int]] = []  # pieces open, by top: (top, which)

    def open_within(top: float, bottom: float) -> list[int]:
        lo = bisect.bisect_left(open_, (top - tall, -1))
        hi = bisect.bisect_right(open_, (bottom, len(curves)))
        return [m for _, m in open_[lo:hi] if curves[m][0][3] >= top]

    for x, kind, n in events:
        if kind == 0:
            y, x1, x2, k = across[n]
            i = bisect.bisect_left(live, (y, n))
            live.insert(i, (y, n))
            owner.insert(i, k)
            for m in open_within(y, y):
                _, curve, j = curves[m]
                if apart(k, j) and curve_meets(curve, (x1, y), (x2, y)):
                    met[k].add(j)
        elif kind == 1:
            box, curve, k = curves[n]
            i = bisect.bisect_left(live, (box[1], -1))
            while i < len(live) and live[i][0] <= box[3]:
                y, x1, x2, j = across[live[i][1]]
                if apart(k, j) and curve_meets(curve, (x1, y), (x2, y)):
                    met[k].add(j)
                i += 1
            for m in open_within(box[1], box[3]):
                _, other, j = curves[m]
                if apart(k, j) and any(
                    _meet(a, b, c, d)
                    for a, b in itertools.pairwise(curve)
                    for c, d in itertools.pairwise(other)
                ):
                    met[k].add(j)
            bisect.insort(open_, (box[1], n))
        elif kind == 2:
            _, y1, y2, k = down[n]
            lo = bisect.bisect_left(live, (y1, -1))
            hi = bisect.bisect_right(live, (y2, len(across)))
            met[k].update(set(owner[lo:hi]) - kin[k])
            for m in open_within(y1, y2):
                _, curve, j = curves[m]
                if apart(k, j) and curve_meets(curve, (x, y1), (x, y2)):
                    met[k].add(j)
        elif kind == 3:
            i = bisect.bisect_left(live, (across[n][0], n))
            del live[i], owner[i]
        else:
            open_.pop(bisect.bisect_left(open_, (curves[n][0][1], n)))
    for runs in (across, down):  # runs on one line whose extents meet
        by: dict[float, list[tuple[float, float, int]]] = defaultdict(list)
        for at_, lo_, hi_, k in runs:
            by[at_].append((lo_, hi_, k))
        for spans in by.values():
            spans.sort()
            reach: list[tuple[float, int]] = []
            for lo_, hi_, k in spans:
                reach = [(h, j) for h, j in reach if h >= lo_]
                met[k].update(j for _, j in reach if j not in kin[k])
                reach.append((hi_, k))
    return len({(min(i, j), max(i, j)) for i, found in enumerate(met) for j in found})
