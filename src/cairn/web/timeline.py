"""Where a project's graph draws each thing: a timeline's geometry, and nothing else.

Pure: no database, no request, no markup. `layout` takes the lanes, the tasks in the list's
order and the dependencies among them, and answers with every position the graph's template
prints. Time runs left to right; a day is a column `ppd` pixels wide, and a task sits at the
centre of its due date's column, so `scale.day(scale.x(d)) == d` and the drag, which floors,
lands on the day a node shows. Undated tasks stack in the tray, left of day 0, in their lanes.
A node is as wide as its title, measured (`text_w`), up to a cap.

The rows are chosen for the arrows ("clean wiring"). Within a lane, a task whose blocker in
the lane ends before it starts continues that blocker's row, so a chain of tasks whose dates
allow is one track and each of its links one straight run. Tracks are packed into rows
first-fit by their start, so no two nodes in a row overlap, and the rows are then ordered by
barycentre sweeps: each row moves toward the rows its arrows join (a lane above draws it up,
a lane below down), so fewer arrows cross. The tray's nodes are ordered the same way.

An arrow leaves a node at the end of its title (and its mark) and enters the waiting node's
glyph; a tray node is entered at its right end. Between, it runs in the channels between rows,
never across a node it doesn't join: a short stub out of the node, along the channel beside
its row, down or up a corridor clear of the rows between, along the channel beside the waiting
node's row, and in. Arrows sharing a stretch of channel take separate tracks in it. An arrow
is late when the blocker is open and due after the task.

Days are counted on ordinals and kept between `date.min` and `date.max`, so any date the
store holds lays out; coordinates print at one decimal (`fmt`), never in exponent form. The
sizes are module names, read when `layout` runs, so a test can change one.
"""

from __future__ import annotations

import bisect
import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

TARGET = 1100  # the axis a typical span is fitted to, in px
FLOOR = 8  # the narrowest day, so a drag can still land on one
CEIL = 64  # the widest day
DAY_SCALE = 30  # from this many px a day, the axis is labelled by day
WEEK_SPAN = 182  # up to this many days, by week; past it, by month
ROW_H = 44  # a node's target: 44 px on any pointer
ROW_GAP = 12  # between two rows: the channel arrows run in
PITCH = ROW_H + ROW_GAP
GLYPH = 16
TITLE_X = GLYPH + 6  # where a title starts in its node
TITLE_MAX = 232  # the widest a title is drawn, about 30 characters
MARK_W = 28  # after a title, room for the blocked mark or a milestone's count
END_W = 8  # after a title with no mark
NODE_MIN = 44  # the narrowest node, a 44 px target
GAP = 16  # between two nodes in a row: room for an arrow's stub out of one and into the next
HEADER_H = 32  # a lane's header
AXIS_H = 36  # the axis, above the lanes, before milestone labels
LABEL_H = 18  # a row of milestone labels
LABEL_ROWS = 3  # past these, a milestone's rule draws no label; its <title> names it
LABEL_W = 168  # a milestone's label above the axis
LANE_NAME_W = 150  # a lane's name in its header
TRAY_PAD = 12
TRAY_MIN = 168  # the tray's width with no wider node in it
TITLE_SIZE = 13  # px: a node's title
TICK_SIZE = 11  # px: the axis's labels
TICK_GAP = 6  # px between two of the axis's labels
STUB = 6  # an arrow's run out of a node, or into one, before it turns
CORNER = 5  # an arrow's turns are rounded this much
CLEAR = CORNER + 3  # how far a run down a corridor keeps from a node
SLOTS = (0, -3, 3, -6, 6)  # the tracks in a channel, as offsets from its middle
SWEEPS = 4  # barycentre passes down and up the lanes

_LAST = date.max.toordinal()

# A sans-serif's widths, in ems, by kind of character: a measure, not a font file.
_NARROW = set("ijl|!.,:;'`")
_SLIM = set("fIrt()[]{}/\\- ")
_WIDE = set("mwMW@%")
SLACK = 1.15  # real system-font titles measured up to 1.07 times the plain sum, bold labels 1.15
_EM_NARROW, _EM_SLIM, _EM_WIDE, _EM_UPPER, _EM_DIGIT, _EM_LOWER = 0.25, 0.33, 0.85, 0.68, 0.58, 0.53


def fmt(value: float) -> str:
    """A coordinate as the template prints it."""
    return f"{value:.1f}"


def _em(ch: str) -> float:
    if ch in _NARROW:
        return _EM_NARROW
    if ch in _SLIM:
        return _EM_SLIM
    if ch in _WIDE:
        return _EM_WIDE
    if ch.isdigit():
        return _EM_DIGIT
    if ch.isupper():
        return _EM_UPPER
    return _EM_LOWER


def text_w(text: str, size: float = TITLE_SIZE) -> float:
    """A line of text's width in px at a font size, by the font's widths for its characters,
    erring wide (`SLACK`), so a title never runs past its node, nor a label into the next."""
    return sum(_em(ch) for ch in text) * size * SLACK


def cut(text: str, width: float, size: float = TITLE_SIZE) -> tuple[str, bool]:
    """The text, or as much of it as fits `width` with an ellipsis; and whether it was cut."""
    if text_w(text, size) <= width:
        return text, False
    room = width - text_w("…", size)
    used = 0.0
    for n, ch in enumerate(text):
        used += _em(ch) * size * SLACK
        if used > room:
            return text[:n].rstrip() + "…", True
    return text, False  # pragma: no cover (the whole text fit)


@dataclass(frozen=True)
class Lane:
    key: str
    label: str


@dataclass(frozen=True)
class Item:
    id: int
    lane: str
    due: date | None
    time: str | None  # the due time, "HH:MM", or None
    title: str
    milestone: bool = False
    done: bool = False
    mark: str | None = None  # what the node shows after its title: "count", "blocked" or None


@dataclass(frozen=True)
class Scale:
    day0: date  # the first column's day
    days: int  # columns
    ppd: int  # pixels a day
    unit: str  # how the axis is labelled: day, week or month
    x0: int  # where day 0 starts; the tray is left of it

    def x(self, day: date) -> float:
        """The centre of a day's column."""
        return self.x0 + (day.toordinal() - self.day0.toordinal() + 0.5) * self.ppd

    def day(self, x: float) -> date:
        """The day whose column holds `x`."""
        n = self.day0.toordinal() + math.floor((x - self.x0) / self.ppd)
        return date.fromordinal(min(max(n, 1), _LAST))


@dataclass(frozen=True)
class Tick:
    x: float  # the left edge of its day's column
    label: str  # "" where the label wouldn't fit beside its neighbours'
    major: bool


@dataclass(frozen=True)
class Band:
    key: str
    label: str
    y: int
    h: int
    name: str  # the label cut to the header's width


@dataclass(frozen=True)
class Box:
    id: int
    lane: str
    x: float  # left edge
    y: int  # top edge
    w: float  # its width: the glyph, the title, and the mark's room
    cx: float  # the glyph's centre
    cy: float
    due: date | None
    title: str  # cut to fit
    cut: bool
    mark: str | None


@dataclass(frozen=True)
class Rule:
    id: int
    x: float
    label: str  # cut to its row's width
    row: int | None  # its label's row above the axis; None past `LABEL_ROWS`


@dataclass(frozen=True)
class Arrow:
    blocker: int
    task: int
    d: str
    late: bool


@dataclass(frozen=True)
class Sizes:
    """The sizes the template draws a node and a lane at, as `layout` placed them."""

    clip_w: int  # a title is clipped to this, past its node's start
    row_h: int
    glyph: int
    header_h: int
    axis_h: int
    label_h: int
    title_x: int


@dataclass(frozen=True)
class Graph:
    width: int
    height: int
    axis_h: int
    sizes: Sizes
    scale: Scale
    today_x: float
    ticks: tuple[Tick, ...]
    bands: tuple[Band, ...]
    boxes: tuple[Box, ...]
    rules: tuple[Rule, ...]
    arrows: tuple[Arrow, ...]


def node_w(item: Item) -> tuple[float, str, bool]:
    """A node's width, its title as drawn and whether that was cut."""
    title, was_cut = cut(item.title, TITLE_MAX)
    after = MARK_W if item.mark else END_W
    return max(NODE_MIN, math.ceil(TITLE_X + text_w(title) + after)), title, was_cut


def scale_for(dates: Iterable[date], today: date, room: float = LABEL_W, x0: int = 0) -> Scale:
    """The scale a span of due dates and today is drawn at: whole pixels a day, fitted to
    `TARGET` between `FLOOR` and `CEIL`, with a day's margin before the first and `room` after
    the last for its node."""
    days = [d.toordinal() for d in dates] + [today.toordinal()]
    first, last = max(1, min(days) - 1), max(days)
    core = last - first + 1
    ppd = max(FLOOR, min(CEIL, TARGET // core))
    unit = "day" if ppd >= DAY_SCALE else "week" if core <= WEEK_SPAN else "month"
    return Scale(date.fromordinal(first), core + math.ceil(room / ppd), ppd, unit, x0 or tray_w())


def tray_w(widest: float = 0) -> int:
    """The tray's width, for its widest node."""
    return math.ceil(max(TRAY_MIN, widest)) + 2 * TRAY_PAD


def _ticks(scale: Scale) -> tuple[Tick, ...]:
    """The axis's ticks, each labelled only where its label fits: month starts and the first
    tick first, then the rest left to right, each kept clear of every label placed."""
    first = scale.day0.toordinal()
    end = min(first + scale.days, _LAST + 1)

    def at(day: date) -> float:
        return scale.x0 + (day.toordinal() - first) * scale.ppd

    out: list[tuple[float, str, bool, bool]] = []  # x, label, major, labelled first
    if scale.unit == "month":
        year, month = scale.day0.year, scale.day0.month
        while True:
            day = date(year, month, 1)
            if day.toordinal() >= end:
                break
            if day >= scale.day0:
                label = f"{day:%b} {day.year}" if month == 1 else f"{day:%b}"
                out.append((at(day), label, month == 1, month == 1))
            if year == date.max.year and month == 12:
                break
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    else:
        for n in range(first, end):
            day = date.fromordinal(n)
            if scale.unit == "day":
                label = f"{day:%b} {day.day}" if day.day == 1 or n == first else str(day.day)
                out.append((at(day), label, day.weekday() == 0, day.day == 1 or n == first))
            elif day.weekday() == 0:
                out.append((at(day), f"{day:%b} {day.day}", day.day <= 7, day.day <= 7))
    taken: list[tuple[float, float]] = []  # the labels placed, by left edge
    shown = set()
    for n in sorted(range(len(out)), key=lambda n: (not out[n][3], n)):
        x, label, _, _ = out[n]
        left, right = x + 3, x + 3 + text_w(label, TICK_SIZE)
        k = bisect.bisect(taken, (left, right))
        clear_before = k == 0 or taken[k - 1][1] + TICK_GAP <= left
        clear_after = k == len(taken) or right + TICK_GAP <= taken[k][0]
        if clear_before and clear_after:
            taken.insert(k, (left, right))
            shown.add(n)
    return tuple(
        Tick(x, label if n in shown else "", major) for n, (x, label, major, _) in enumerate(out)
    )


def first_fit(spans: Sequence[tuple[float, float]]) -> list[int]:
    """Rows for spans (left, right) coming in ascending left order, each in the first row whose
    last span ends `GAP` before it."""
    ends: list[float] = []
    rows = []
    for left, right in spans:
        row = next((r for r, end in enumerate(ends) if end + GAP <= left), len(ends))
        if row == len(ends):
            ends.append(right)
        ends[row] = right
        rows.append(row)
    return rows


def _tracks(
    dated: Sequence[Item],
    span: dict[int, tuple[float, float]],
    blockers: dict[int, list[int]],
    order: dict[int, int],
) -> list[list[int]]:
    """A lane's chains: each task, in date order, continues the track of a blocker of its in
    the lane that is still a track's last and ends `GAP` before it starts (the nearest such
    blocker, then the earliest in the list), or starts a track of its own."""
    tracks: list[list[int]] = []
    last: dict[int, int] = {}  # a track's last task → the track
    for item in dated:
        left = span[item.id][0]
        ends = [
            (span[b][1], -order[b], b)
            for b in blockers.get(item.id, ())
            if b in last and span[b][1] + GAP <= left
        ]
        if ends:
            *_, b = max(ends)
            track = last.pop(b)
            tracks[track].append(item.id)
        else:
            track = len(tracks)
            tracks.append([item.id])
        last[item.id] = track
    return tracks


def _order(
    slots: list[list[list[int]]],
    tray: list[list[int]],
    near: dict[int, list[int]],
    passes: int = SWEEPS,
) -> None:
    """Orders each lane's rows, and its tray, toward what their arrows join, in place.

    `slots[k]` holds lane k's dated rows (each a list of tasks), `tray[k]` its undated tasks,
    one a row; `near` each task's other ends. A task sits at its lane's first row plus its
    row's place. Each pass goes down the lanes, then back up; in each lane the rows are sorted
    by the mean place of what their tasks join, a row joining nothing keeping its place, ties
    by place, and the tray likewise."""
    if not near:
        return
    first = []
    at = 0
    for rows, undated in zip(slots, tray, strict=True):
        first.append(at)
        at += max(1, len(rows), len(undated))
    where: dict[int, float] = {}
    for k, (rows, undated) in enumerate(zip(slots, tray, strict=True)):
        for r, row in enumerate(rows):
            where.update(dict.fromkeys(row, first[k] + r))
        where.update({t: first[k] + n for n, t in enumerate(undated)})

    def resort(groups: list[list[int]], base: int) -> list[list[int]]:
        keys = []
        for place, group in enumerate(groups):
            mine = set(group)
            others = [where[o] for t in group for o in near.get(t, ()) if o not in mine]
            keys.append((sum(others) / len(others) if others else base + place, place))
        by = sorted(range(len(groups)), key=lambda n: keys[n])
        moved = [groups[n] for n in by]
        for place, group in enumerate(moved):
            where.update(dict.fromkeys(group, base + place))
        return moved

    lanes = list(range(len(slots)))
    for n in range(passes):
        for k in lanes if n % 2 == 0 else lanes[::-1]:
            slots[k][:] = resort(slots[k], first[k])
            tray[k][:] = [g[0] for g in resort([[t] for t in tray[k]], first[k])]


@dataclass
class _Lane:
    """A lane as `layout` places it: where it starts, its rows and the nodes in each."""

    key: str
    y: int
    rows: int
    boxes: dict[int, list[tuple[float, float, int]]] = field(default_factory=dict)  # by row


def _route(
    a: Box, b: Box, ra: int, rb: int, occupied, corridor
) -> tuple[list[list[float]], list[tuple[int, float]]]:
    """An arrow's corners from blocker `a` (in global row `ra`) to waiting `b` (row `rb`), and
    its runs along channels: (index of the run's first corner, the channel's y)."""
    if b.due is None:  # into the tray: at its right end, from the right
        end, inward = [b.x + b.w + 2, b.cy], 1
    else:  # into the glyph, from the left
        end, inward = [b.x - 2, b.cy], -1
    if b.due is None and a.due is not None:  # leaves its glyph's side, toward the tray
        start, outward = [a.x - 2, a.cy], -1
    else:  # leaves the end of its title
        start, outward = [a.x + a.w, a.cy], 1
    straight = ra == rb and outward == 1 and inward == -1 and start[0] <= end[0]
    if straight and not occupied(ra, start[0], end[0], {a.id, b.id}):
        return [start, end], []
    p = [start[0] + outward * STUB, start[1]]
    q = [end[0] + inward * STUB, end[1]]
    below = rb > ra or rb == ra
    cs = a.y + ROW_H + ROW_GAP / 2 if below else a.y - ROW_GAP / 2
    ct = b.y - ROW_GAP / 2 if rb > ra else b.y + ROW_H + ROW_GAP / 2
    if cs == ct:
        return [start, p, [p[0], cs], [q[0], cs], q, end], [(2, cs)]
    x = corridor(min(cs, ct), max(cs, ct), p[0], q[0])
    points = [start, p, [p[0], cs], [x, cs], [x, ct], [q[0], ct], q, end]
    return points, [(2, cs), (4, ct)]


def _slots(runs: list[tuple[list[list[float]], int, float]]) -> None:
    """Separate tracks for the runs that share a stretch of a channel: in each channel, in
    order of their left ends, each run takes the first track clear of it, by `SLOTS`."""
    by: dict[float, list[tuple[float, float, list[list[float]], int]]] = defaultdict(list)
    for points, n, y in runs:
        left, right = sorted((points[n][0], points[n + 1][0]))
        by[y].append((left, right, points, n))
    for y in sorted(by):
        ends: list[float] = []
        for left, right, points, n in sorted(by[y], key=lambda r: (r[0], r[1])):
            track = next((t for t, end in enumerate(ends) if end + 2 < left), len(ends))
            if track == len(ends):
                ends.append(right)
            ends[track] = right
            offset = SLOTS[track % len(SLOTS)]
            points[n][1] = y + offset
            points[n + 1][1] = y + offset


def _draw(points: list[list[float]], width: int, height: int) -> str:
    """A path through the corners, each turn rounded, every point kept inside the canvas."""
    pts: list[tuple[float, float]] = []
    for x, y in points:
        p = (min(max(x, 0.0), width), min(max(y, 0.0), height))
        if pts and abs(pts[-1][0] - p[0]) < 0.05 and abs(pts[-1][1] - p[1]) < 0.05:
            continue
        if len(pts) >= 2:  # drop a corner that turns nothing
            (x1, y1), (x2, y2) = pts[-2], pts[-1]
            if (abs(x1 - x2) < 0.05 and abs(x2 - p[0]) < 0.05) or (
                abs(y1 - y2) < 0.05 and abs(y2 - p[1]) < 0.05
            ):
                pts[-1] = p
                continue
        pts.append(p)
    out = [f"M{fmt(pts[0][0])} {fmt(pts[0][1])}"]
    for n in range(1, len(pts) - 1):
        (ax, ay), (bx, by), (cx, cy) = pts[n - 1], pts[n], pts[n + 1]
        la, lc = math.hypot(bx - ax, by - ay), math.hypot(cx - bx, cy - by)
        r = min(CORNER, la / 2, lc / 2)
        sx, sy = bx - (bx - ax) / la * r, by - (by - ay) / la * r
        ex, ey = bx + (cx - bx) / lc * r, by + (cy - by) / lc * r
        out.append(f"L{fmt(sx)} {fmt(sy)}Q{fmt(bx)} {fmt(by)} {fmt(ex)} {fmt(ey)}")
    out.append(f"L{fmt(pts[-1][0])} {fmt(pts[-1][1])}")
    return "".join(out)


def _late(blocker: Item, task: Item) -> bool:
    """The blocker is open and due after the task: a later day, or the same day at a later
    time when both have one. Never with an undated end."""
    if blocker.done or blocker.due is None or task.due is None:
        return False
    if blocker.due != task.due:
        return blocker.due > task.due
    return bool(blocker.time and task.time and blocker.time > task.time)


def layout(
    lanes: Sequence[Lane],
    items: Sequence[Item],
    edges: Iterable[tuple[int, int]],
    today: date,
    *,
    rows: str = "wired",
) -> Graph:
    """Every position the graph draws. `items` come in the list's order, which breaks every
    tie; an item in no lane given is left out, and so is an edge with an end not drawn, a
    duplicate or a task waiting on itself, so each arrow is drawn once. `rows="first-fit"`
    packs each lane's rows by date alone, as the wiring is measured against."""
    known = {lane.key for lane in lanes}
    items = [i for i in items if i.lane in known]
    order = {item.id: n for n, item in enumerate(items)}
    item = {i.id: i for i in items}
    links = sorted({(b, t) for b, t in edges if b != t and b in item and t in item})
    sized = {i.id: node_w(i) for i in items}
    widest_tray = max((sized[i.id][0] for i in items if i.due is None), default=0)
    room = max((sized[i.id][0] for i in items if i.due), default=0)
    scale = scale_for(
        (i.due for i in items if i.due), today, max(room, LABEL_W), tray_w(widest_tray)
    )
    milestones = sorted(
        (i for i in items if i.milestone and i.due), key=lambda i: (i.due, order[i.id])
    )
    label_rows = first_fit([(scale.x(m.due), scale.x(m.due) + LABEL_W) for m in milestones])
    rules = tuple(
        Rule(m.id, scale.x(m.due), cut(m.title, LABEL_W - GAP)[0], r if r < LABEL_ROWS else None)
        for m, r in zip(milestones, label_rows, strict=True)
    )
    axis_h = AXIS_H + min(max(label_rows, default=-1) + 1, LABEL_ROWS) * LABEL_H
    blockers: dict[int, list[int]] = defaultdict(list)
    waiters: dict[int, list[int]] = defaultdict(list)
    for b, t in links:
        blockers[t].append(b)
        waiters[b].append(t)

    # Each lane's rows: by chains, packed, then ordered toward what they join.
    slots: list[list[list[int]]] = []  # each lane's dated rows, each its tasks
    trays: list[list[int]] = []
    for lane in lanes:
        mine = [i for i in items if i.lane == lane.key]
        dated = sorted((i for i in mine if i.due), key=lambda i: (i.due, order[i.id]))
        span = {}
        for i in dated:
            left = scale.x(i.due) - GLYPH / 2
            span[i.id] = (left, left + sized[i.id][0])
        if rows == "first-fit":
            tracks = [[i.id] for i in dated]
        else:
            local = {t: [b for b in bs if b in span] for t, bs in blockers.items() if t in span}
            tracks = _tracks(dated, span, local, order)
        packed = first_fit([(span[t[0]][0], span[t[-1]][1]) for t in tracks])
        lane_slots: list[list[int]] = [[] for _ in range(max(packed, default=-1) + 1)]
        for track, r in zip(tracks, packed, strict=True):
            lane_slots[r] += track
        slots.append(lane_slots)
        trays.append([i.id for i in mine if i.due is None])
    if rows != "first-fit":
        near = {t: blockers.get(t, []) + waiters.get(t, []) for t in item}
        _order(slots, trays, {t: n for t, n in near.items() if n})
    row_of: dict[int, int] = {}  # a task's row in its lane, the tray's included
    lane_rows: dict[str, int] = {}
    for lane, lane_slots, tray in zip(lanes, slots, trays, strict=True):
        for r, row in enumerate(lane_slots):
            row_of.update(dict.fromkeys(row, r))
        row_of.update({t: n for n, t in enumerate(tray)})
        lane_rows[lane.key] = max(1, len(lane_slots), len(tray))

    # Where each lane and node is.
    boxes: list[Box] = []
    bands = []
    placed: list[_Lane] = []
    y = axis_h
    for lane in lanes:
        count = lane_rows[lane.key]
        top = y + HEADER_H
        here = _Lane(lane.key, y, count)
        mine = [i for i in items if i.lane == lane.key]
        tray = sorted((i for i in mine if i.due is None), key=lambda i: row_of[i.id])
        dated = sorted((i for i in mine if i.due), key=lambda i: (i.due, order[i.id]))
        for i in [*tray, *dated]:
            w, title, was_cut = sized[i.id]
            left = TRAY_PAD if i.due is None else scale.x(i.due) - GLYPH / 2
            r = row_of[i.id]
            at = top + r * PITCH + ROW_GAP // 2
            boxes.append(
                Box(
                    i.id,
                    lane.key,
                    left,
                    at,
                    w,
                    left + GLYPH / 2,
                    at + ROW_H / 2,
                    i.due,
                    title,
                    was_cut,
                    i.mark,
                )
            )
            here.boxes.setdefault(r, []).append((left, left + w, i.id))
        height = HEADER_H + count * PITCH
        name, _ = cut(lane.label, LANE_NAME_W)
        bands.append(Band(lane.key, lane.label, y, height, name))
        placed.append(here)
        y += height
    width = scale.x0 + scale.days * scale.ppd

    # The rows top to bottom across the lanes, for the corridors between them.
    row_y: list[float] = []  # each global row's top
    row_boxes: list[list[tuple[float, float, int]]] = []
    first_row: dict[str, int] = {}
    headers: list[tuple[float, float]] = []  # each lane's header, and its name's right end
    for here, lane in zip(placed, lanes, strict=True):
        first_row[here.key] = len(row_y)
        headers.append((here.y + HEADER_H / 2, TRAY_PAD + 20 + text_w(lane.label[:24])))
        for r in range(here.rows):
            row_y.append(here.y + HEADER_H + r * PITCH + ROW_GAP // 2)
            row_boxes.append(sorted(here.boxes.get(r, [])))
    global_row = {}
    for box in boxes:
        lane_first = first_row[box.lane]
        global_row[box.id] = lane_first + row_of[box.id]

    def occupied(r: int, left: float, right: float, ends: set[int]) -> bool:
        return any(lo < right and hi > left and i not in ends for lo, hi, i in row_boxes[r])

    def corridor(top: float, bottom: float, want: float, near: float) -> float:
        """An x for a run from channel `top` down to channel `bottom` that crosses no node in
        the rows between, nor a lane's name: the clear x between `want` and `near` nearest to
        `near`, else the nearest clear x beyond them."""
        blocked = []
        first = bisect.bisect_left(row_y, top)
        for r in range(first, len(row_y)):
            if row_y[r] > bottom:
                break
            if row_y[r] + ROW_H <= bottom:
                blocked += [(lo - CLEAR, hi + CLEAR) for lo, hi, _ in row_boxes[r]]
        blocked += [(0, right + CLEAR) for mid, right in headers if top < mid < bottom]
        if not blocked:
            return near
        blocked.sort()
        merged: list[list[float]] = []
        for lo, hi in blocked:
            if merged and lo <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])

        def clear(x: float) -> bool:
            k = bisect.bisect([m[0] for m in merged], x) - 1
            return k < 0 or x >= merged[k][1]

        lo, hi = sorted((want, near))
        candidates = [near, want] + [e for m in merged for e in m if lo <= e <= hi]
        inside = [x for x in candidates if lo <= x <= hi and clear(x)]
        if inside:
            return min(inside, key=lambda x: abs(x - near))
        beyond = [e for m in merged for e in m if clear(e)]
        return min(beyond, key=lambda x: abs(x - near)) if beyond else near

    where = {box.id: box for box in boxes}
    routed = []
    runs = []
    for b, t in links:
        points, along = _route(where[b], where[t], global_row[b], global_row[t], occupied, corridor)
        routed.append((b, t, points))
        runs += [(points, n, cy) for n, cy in along]
    _slots(runs)
    arrows = tuple(
        Arrow(b, t, _draw(points, width, y), _late(item[b], item[t])) for b, t, points in routed
    )
    return Graph(
        width=width,
        height=y,
        axis_h=axis_h,
        sizes=Sizes(TITLE_X + TITLE_MAX + 2, ROW_H, GLYPH, HEADER_H, AXIS_H, LABEL_H, TITLE_X),
        scale=scale,
        today_x=scale.x(today),
        ticks=_ticks(scale),
        bands=tuple(bands),
        boxes=tuple(boxes),
        rules=rules,
        arrows=arrows,
    )
