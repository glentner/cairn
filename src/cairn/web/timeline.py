"""Where a project's graph draws each thing: a timeline's geometry, and nothing else.

Pure: no database, no request, no markup. `layout` takes the lanes, the tasks in the list's
order and the dependencies among them, and answers with every position the graph's template
prints. Time runs left to right; a day is a column `ppd` pixels wide, and a task sits at the
centre of its due date's column, so `scale.day(scale.x(d)) == d` and the drag, which floors,
lands on the day a node shows. Undated tasks stack in the tray, left of day 0, in their lanes.
Within a lane, dated tasks are packed into rows first-fit by date, which for boxes of one
width is optimal, so no two overlap. An arrow runs from a blocker to the task that waits on
it, and is late when the blocker is open and due after that task.

Days are counted on ordinals and kept between `date.min` and `date.max`, so any date the
store holds lays out; coordinates print at one decimal (`fmt`), never in exponent form. The
sizes are module names, read when `layout` runs, so a test can change one.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

TARGET = 1100  # the axis a typical span is fitted to, in px
FLOOR = 8  # the narrowest day, so a drag can still land on one
CEIL = 64  # the widest day
DAY_SCALE = 30  # from this many px a day, the axis is labelled by day
WEEK_SPAN = 182  # up to this many days, by week; past it, by month
NODE_W = 168  # a node's box: its glyph, its title and its mark
ROW_H = 44  # a row, and a node's target: 44 px on any pointer
GLYPH = 16
GAP = 8  # between two boxes in a row
HEADER_H = 32  # a lane's header
AXIS_H = 36  # the axis, above the lanes, before milestone labels
LABEL_H = 18  # a row of milestone labels
LABEL_ROWS = 3  # past these, a milestone's rule draws no label; its <title> names it
LABEL_W = NODE_W
TRAY_PAD = 12
CHAR_W = 7.2  # a wide average for the interface's font at 13 px
TITLE_PAD = GLYPH + 6 + 28  # before a title, and room after it for the blocked mark or count
BEND = 40  # how far an arrow swings out before it turns

_LAST = date.max.toordinal()


def fmt(value: float) -> str:
    """A coordinate as the template prints it."""
    return f"{value:.1f}"


def budget(width: float) -> int:
    """How many characters fit a width, by the font's average."""
    return int(width // CHAR_W)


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
    label: str
    major: bool


@dataclass(frozen=True)
class Band:
    key: str
    label: str
    y: int
    h: int
    name: str  # the label cut to a title's budget


@dataclass(frozen=True)
class Box:
    id: int
    lane: str
    x: float  # left edge
    y: int  # top edge
    cx: float  # the glyph's centre
    cy: float
    due: date | None
    title: str  # cut to fit
    cut: bool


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

    node_w: int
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


def scale_for(dates: Iterable[date], today: date) -> Scale:
    """The scale a span of due dates and today is drawn at: whole pixels a day, fitted to
    `TARGET` between `FLOOR` and `CEIL`, with a day's margin before the first and room after
    the last for its box."""
    days = [d.toordinal() for d in dates] + [today.toordinal()]
    first, last = max(1, min(days) - 1), max(days)
    core = last - first + 1
    ppd = max(FLOOR, min(CEIL, TARGET // core))
    unit = "day" if ppd >= DAY_SCALE else "week" if core <= WEEK_SPAN else "month"
    return Scale(date.fromordinal(first), core + math.ceil(NODE_W / ppd), ppd, unit, tray_w())


def tray_w() -> int:
    return NODE_W + 2 * TRAY_PAD


def _ticks(scale: Scale) -> tuple[Tick, ...]:
    first = scale.day0.toordinal()
    end = min(first + scale.days, _LAST + 1)

    def at(day: date) -> float:
        return scale.x0 + (day.toordinal() - first) * scale.ppd

    out = []
    if scale.unit == "month":
        year, month = scale.day0.year, scale.day0.month
        while True:
            day = date(year, month, 1)
            if day.toordinal() >= end:
                break
            if day >= scale.day0:
                label = f"{day:%b} {day.year}" if month == 1 else f"{day:%b}"
                out.append(Tick(at(day), label, month == 1))
            if year == date.max.year and month == 12:
                break
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        return tuple(out)
    for n in range(first, end):
        day = date.fromordinal(n)
        if scale.unit == "day":
            label = f"{day:%b} {day.day}" if day.day == 1 or n == first else str(day.day)
            out.append(Tick(at(day), label, day.weekday() == 0))
        elif day.weekday() == 0:
            out.append(Tick(at(day), f"{day:%b} {day.day}", day.day <= 7))
    return tuple(out)


def _pack(lefts: Sequence[float], width: float) -> list[int]:
    """First-fit rows for boxes whose left edges come in ascending order."""
    ends: list[float] = []
    rows = []
    for left in lefts:
        row = next((r for r, end in enumerate(ends) if end <= left), len(ends))
        if row == len(ends):
            ends.append(0)
        ends[row] = left + width + GAP
        rows.append(row)
    return rows


def _cut(title: str, width: float) -> tuple[str, bool]:
    fits = budget(width)
    return (title, False) if len(title) <= fits else (title[: fits - 1] + "…", True)


def _path(*segments: tuple[tuple[float, float], ...], width: int, height: int) -> str:
    """A path through cubic segments, each point kept inside the canvas."""

    def point(p: tuple[float, float]) -> str:
        return f"{fmt(min(max(p[0], 0), width))} {fmt(min(max(p[1], 0), height))}"

    start, *_ = segments[0]
    curves = "".join("C" + " ".join(point(p) for p in seg[1:]) for seg in segments)
    return f"M{point(start)}{curves}"


def _arrow(a: Box, b: Box, width: int, height: int) -> str:
    """From blocker `a` into waiting `b`: into a dated glyph from its left, into a tray node
    at its right end."""
    if b.due is None:
        ex, ey = b.x + NODE_W, b.cy
        if a.due is None:  # tray to tray: out of one's right end and back into the other's
            sx, sy = a.x + NODE_W, a.cy
            seg = ((sx, sy), (sx + BEND, sy), (ex + BEND, ey), (ex, ey))
        else:  # into the tray: out of the blocker's glyph, leftward
            sx, sy = a.cx - GLYPH / 2 - 2, a.cy
            k = max((sx - ex) / 2, 20)
            seg = ((sx, sy), (sx - k, sy), (ex + k, ey), (ex, ey))
        return _path(seg, width=width, height=height)
    ex, ey = b.cx - GLYPH / 2 - 2, b.cy
    sx, sy = a.x + NODE_W, a.cy
    if a.due is None:  # out of the tray, to the right
        k = max((ex - sx) / 2, 20)
        return _path(((sx, sy), (sx + k, sy), (ex - k, ey), (ex, ey)), width=width, height=height)
    if ex - sx >= 2 * GAP:  # forward with room: end to glyph
        k = min((ex - sx) / 2, BEND)
        return _path(((sx, sy), (sx + k, sy), (ex - k, ey), (ex, ey)), width=width, height=height)
    if b.cx > a.cx and b.y != a.y:  # forward, under the blocker's title: out of its glyph
        cy = a.cy + (GLYPH / 2 + 1) * (1 if ey > a.cy else -1)
        k = min((ex - a.cx) / 2, BEND)
        return _path(((a.cx, cy), (a.cx, ey), (ex - k, ey), (ex, ey)), width=width, height=height)
    yb = b.y + ROW_H - 4  # backward or the same day: out, down to the gutter, and back in
    mx = (sx + ex) / 2
    return _path(
        ((sx, sy), (sx + BEND, sy), (sx + BEND, yb), (mx, yb)),
        ((mx, yb), (ex - BEND, yb), (ex - BEND, ey), (ex, ey)),
        width=width,
        height=height,
    )


def _late(blocker: Item, task: Item) -> bool:
    """The blocker is open and due after the task: a later day, or the same day at a later
    time when both have one. Never with an undated end."""
    if blocker.done or blocker.due is None or task.due is None:
        return False
    if blocker.due != task.due:
        return blocker.due > task.due
    return bool(blocker.time and task.time and blocker.time > task.time)


def layout(
    lanes: Sequence[Lane], items: Sequence[Item], edges: Iterable[tuple[int, int]], today: date
) -> Graph:
    """Every position the graph draws. `items` come in the list's order, which breaks every
    tie; an item in no lane given is left out, and so is an edge with an end not drawn, a
    duplicate or a task waiting on itself, so each arrow is drawn once."""
    scale = scale_for((i.due for i in items if i.due), today)
    order = {item.id: n for n, item in enumerate(items)}
    milestones = sorted(
        (i for i in items if i.milestone and i.due), key=lambda i: (i.due, order[i.id])
    )
    label_rows = _pack([scale.x(m.due) for m in milestones], LABEL_W)
    rules = tuple(
        Rule(m.id, scale.x(m.due), _cut(m.title, LABEL_W - GAP)[0], r if r < LABEL_ROWS else None)
        for m, r in zip(milestones, label_rows, strict=True)
    )
    axis_h = AXIS_H + min(max(label_rows, default=-1) + 1, LABEL_ROWS) * LABEL_H
    boxes: list[Box] = []
    bands = []
    y = axis_h
    for lane in lanes:
        mine = [i for i in items if i.lane == lane.key]
        tray = [i for i in mine if i.due is None]
        dated = sorted((i for i in mine if i.due), key=lambda i: (i.due, order[i.id]))
        lefts = [scale.x(i.due) - GLYPH / 2 for i in dated]
        rows = _pack(lefts, NODE_W)
        height = HEADER_H + max(1, max(rows, default=-1) + 1, len(tray)) * ROW_H
        top = y + HEADER_H
        placed = [(i, TRAY_PAD, n) for n, i in enumerate(tray)]
        placed += list(zip(dated, lefts, rows, strict=True))
        for item, left, row in placed:
            title, cut = _cut(item.title, NODE_W - TITLE_PAD)
            at = top + row * ROW_H
            boxes.append(
                Box(
                    item.id,
                    lane.key,
                    left,
                    at,
                    left + GLYPH / 2,
                    at + ROW_H / 2,
                    item.due,
                    title,
                    cut,
                )
            )
        name, _ = _cut(lane.label, NODE_W - TITLE_PAD)
        bands.append(Band(lane.key, lane.label, y, height, name))
        y += height
    width = scale.x0 + scale.days * scale.ppd
    where = {box.id: box for box in boxes}
    item = {i.id: i for i in items}
    arrows = tuple(
        Arrow(
            blocker,
            task,
            _arrow(where[blocker], where[task], width, y),
            _late(item[blocker], item[task]),
        )
        for blocker, task in sorted(set(edges))
        if blocker != task and blocker in where and task in where
    )
    return Graph(
        width=width,
        height=y,
        axis_h=axis_h,
        sizes=Sizes(NODE_W, ROW_H, GLYPH, HEADER_H, AXIS_H, LABEL_H, GLYPH + 6),
        scale=scale,
        today_x=scale.x(today),
        ticks=_ticks(scale),
        bands=tuple(bands),
        boxes=tuple(boxes),
        rules=rules,
        arrows=arrows,
    )
