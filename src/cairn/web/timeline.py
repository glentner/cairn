"""Where a project's graph draws each thing: a timeline's geometry, and nothing else.

Pure: no database, no request, no markup. `layout` takes the lanes, the tasks in the list's
order and the dependencies among them, and answers with every position the graph's template
prints. Time runs left to right; a day is a column `ppd` pixels wide, and a task sits at the
centre of its due date's column, so `scale.day(scale.x(d)) == d` and the drag, which floors,
lands on the day a node shows. Undated tasks stack in the tray, left of day 0, in their lanes.
A node is as wide as its title, measured (`text_w`), up to a cap.

The rows are chosen for the arrows ("trackfall"), in each lane from its own links alone, so a
change in one lane moves no other lane's rows except through its links. A task with exactly one
blocker in its lane continues that blocker's row where the link can run straight, so a chain
is one track; a task waiting on several starts its own. Each track is placed whole, by its
first task's date: below that task's blockers in the lane, on the first row where it fits and
each link into it can be an L (down the blocker's column, right into the task's glyph); with
no such blocker, on the first row from the top where it fits. A track placed later starts no
further left, so it never reaches back into an L already laid. So a chain steps down its lane
left to right, and a task waiting on several sits below them. Undated tasks stack in the
tray, in the list's order, one a row.

An arrow leaves a dated node at its glyph, down (up toward a waiting node above), and enters
the waiting node's glyph from the left; a link straight along one row leaves from the end of
its title. A tray node is left and entered at its right end, through the gutter between the
tray and day 0. Each arrow takes the first shape that fits: straight; an L; a Z through the
channel by the blocker's row, or a hook through the waiting row's; stairs through the rows
between; a detour round them; a late link back along a channel, left of the task; into the
tray, along a channel to the gutter. Runs down go only where the rows they cross leave room,
runs across only in the channels between rows, so no arrow crosses a node it doesn't join nor
a date under a title. A milestone's rule is an occupied column: no run down comes within
`RULE_CLEAR` of it where it is drawn, and it breaks at the rows of the tasks due its day,
where their arrows leave and enter, and along each run down out of their glyphs. Runs
sharing a channel, and runs down sharing a column, are spread over tracks by what they share
(one blocker, one waiting task: an arrow's last run down is always its task's) and kept apart
otherwise. The tray is wide enough that every run down keeps right of the longest lane's name.
An arrow is late when the blocker is open and due after the task.

The rows are drawn this way alone; `rows="first-fit"` (rows packed by date alone, under the
same routing) is the yardstick the wiring tests measure crossings against.

Days are counted on ordinals and kept between `date.min` and `date.max`, so any date the
store holds lays out; coordinates print at one decimal (`fmt`), never in exponent form. The
sizes are module names, read when `layout` runs, so a test can change one.
"""

from __future__ import annotations

import bisect
import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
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
BESIDE = (-3, 3, -6, 6, -9, 9, -12, 12)  # the tracks beside a column a run down may move to
GLYPH_R = 7  # a glyph's radius: an arrow leaves its bottom, or its top
RULE_CLEAR = 6  # how far a run down keeps from a milestone's rule
NAME_X = TRAY_PAD + 20  # where a lane's name may start in its header (after a swatch)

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


class _Ems(dict):
    """Each character's width in ems, worked out once."""

    def __missing__(self, ch: str) -> float:
        self[ch] = _em(ch)
        return self[ch]


_EMS = _Ems()


def text_w(text: str, size: float = TITLE_SIZE) -> float:
    """A line of text's width in px at a font size, by the font's widths for its characters,
    erring wide (`SLACK`), so a title never runs past its node, nor a label into the next."""
    return sum(map(_EMS.__getitem__, text)) * size * SLACK


def cut(text: str, width: float, size: float = TITLE_SIZE) -> tuple[str, bool]:
    """The text, or as much of it as fits `width` with an ellipsis; and whether it was cut."""
    if text_w(text, size) <= width:
        return text, False
    room = width - text_w("…", size)
    used = 0.0
    for n, ch in enumerate(text):
        used += _EMS[ch] * size * SLACK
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
    name_w: float  # the name's width, measured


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
    spans: tuple[tuple[float, float], ...] = ()  # the stretches it is drawn down the canvas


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


def tray_w(widest: float = 0, name: float = 0) -> int:
    """The tray's width, for its widest node, and wide enough that the widest lane's name ends
    clear of every run down: those keep right of the gutter, `TRAY_PAD / 2` short of day 0."""
    return max(
        math.ceil(max(TRAY_MIN, widest)) + 2 * TRAY_PAD,
        math.ceil(NAME_X + name + CLEAR + TRAY_PAD / 2),
    )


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


class _Rows:
    """A lane's rows as the tracks placed in each, each by its extent. A row's tracks never
    overlap, so they are kept sorted and found by bisection."""

    def __init__(self) -> None:
        self.starts: list[list[float]] = []  # each row's tracks' left ends, sorted
        self.ends: list[list[float]] = []  # their right ends, in the same order

    def hits(self, r: int, lo: float, hi: float) -> bool:
        """Whether a track in row `r` reaches into (lo, hi)."""
        if r >= len(self.starts):
            return False
        n = bisect.bisect_left(self.starts[r], hi) - 1
        return n >= 0 and self.ends[r][n] > lo

    def add(self, r: int, lo: float, hi: float) -> None:
        while len(self.starts) <= r:
            self.starts.append([])
            self.ends.append([])
        n = bisect.bisect_left(self.starts[r], lo)
        self.starts[r].insert(n, lo)
        self.ends[r].insert(n, hi)

    def __len__(self) -> int:
        return len(self.starts)


def _trackfall(
    dated: Sequence[Item],
    span: dict[int, tuple[float, float]],
    cx: dict[int, float],
    local: dict[int, list[int]],
    order: dict[int, int],
) -> list[list[int]]:
    """A lane's rows from its own links. Chains first: a task with exactly one blocker in the
    lane continues that blocker's track where the link can run straight (`_tracks`); a task
    waiting on several starts its own. Then each track whole, by its first task's date: below
    every in-lane blocker of that task whose glyph is left of it, on the first row where the
    track fits and each link into it can be an L (down its blocker's column, through rows
    that leave the column clear, then right along the task's row into its glyph); else on the
    first row below them where it fits; a track with no such blocker on the first row from the
    top where it fits. Tracks are placed in their first tasks' order, so none placed later
    starts further left, and none reaches back into an L already laid: the L needs no room
    kept for it."""
    solo = {t: bs for t, bs in local.items() if len(bs) == 1}
    rows = _Rows()
    row: dict[int, int] = {}
    for track in _tracks(dated, span, solo, order):
        head = track[0]
        left, right = span[head][0], span[track[-1]][1]
        bs = [a for a in local.get(head, ()) if a in row and cx[a] < left - STUB]

        def fits(r: int, left: float = left, right: float = right) -> bool:
            return not rows.hits(r, left - GAP, right + GAP)

        def l_ok(a: int, r: int, left: float = left) -> bool:  # r is below a's row
            x = cx[a]
            if any(rows.hits(k, x - CLEAR, x + CLEAR) for k in range(row[a] + 1, r)):
                return False
            return not rows.hits(r, x - CLEAR, left)

        if bs:
            below = max(row[a] for a in bs) + 1
            choice = next(
                (r for r in range(below, len(rows) + 1) if fits(r) and all(l_ok(a, r) for a in bs)),
                None,
            )
            if choice is None:
                choice = next(r for r in range(below, len(rows) + 2) if fits(r))
        else:
            choice = next(r for r in range(len(rows) + 1) if fits(r))
        row.update(dict.fromkeys(track, choice))
        rows.add(choice, left, right)
    out: list[list[int]] = [[] for _ in range(max(row.values(), default=-1) + 1)]
    for i in dated:
        out[row[i.id]].append(i.id)
    return out


def _clear(merged: list[list[float]], x: float) -> bool:
    k = bisect.bisect_right([m[0] for m in merged], x) - 1
    return k < 0 or x >= merged[k][1]


class _Router:
    """Each arrow's corners, given where every row is and what lies in it. A run down keeps
    `CLEAR` from every node in the rows it crosses and `RULE_CLEAR` from every milestone's
    rule where the rule is drawn, and never goes left of the gutter, so it never crosses a
    lane's name (`tray_w`)."""

    def __init__(self, row_y: list[float], row_boxes: list[list[tuple[float, float, int]]],
                 rules: list[tuple[float, float, float]], x0: float) -> None:  # fmt: skip
        self.row_y, self.row_boxes, self.rules = row_y, row_boxes, rules
        self.yielded: list[tuple[float, float, float]] = []  # hooks a rule breaks for
        self.gutter = x0 - TRAY_PAD / 2  # between the tray and day 0
        self.wide = [self._merge([(a - CLEAR, b + CLEAR) for a, b, _ in r]) for r in row_boxes]
        self.wide_at = [[m[0] for m in r] for r in self.wide]

    def clear_through(self, ra: int, rb: int, x: float) -> bool:
        """Whether a run down at `x` between rows `ra` and `rb` (both left out) keeps clear of
        every node and rule there."""
        lo, hi = sorted((ra, rb))
        for r in range(lo + 1, hi):
            k = bisect.bisect_right(self.wide_at[r], x) - 1
            if k >= 0 and x < self.wide[r][k][1]:
                return False
        return all(not lo_ < x < hi_ for lo_, hi_ in self.ruled(*self.between(ra, rb)))

    def between(self, ra: int, rb: int) -> tuple[float, float]:
        """The heights a run down from row `ra` to row `rb` may take: centre to centre."""
        lo, hi = sorted((ra, rb))
        return self.row_y[lo] + ROW_H / 2, self.row_y[hi] + ROW_H / 2

    def ruled(self, y1: float, y2: float) -> list[tuple[float, float]]:
        """Where a run down between heights `y1` and `y2` would come near a rule drawn there."""
        return [
            (x - RULE_CLEAR, x + RULE_CLEAR) for x, top, end in self.rules if top < y2 and y1 < end
        ]

    def below(self, r: int) -> float:
        return self.row_y[r] + ROW_H + ROW_GAP / 2

    def above(self, r: int) -> float:
        return self.row_y[r] - ROW_GAP / 2

    def row_clear(self, r: int, x1: float, x2: float, ends: set[int]) -> bool:
        return not any(lo < x2 and hi > x1 and i not in ends for lo, hi, i in self.row_boxes[r])

    def _merge(self, spans: list[tuple[float, float]]) -> list[list[float]]:
        merged: list[list[float]] = []
        for lo, hi in sorted(spans):
            if merged and lo <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        return merged

    def blocked(self, ra: int, rb: int) -> list[list[float]]:
        """Where a vertical may not run between rows `ra` and `rb` (both left out): near a
        node, or a rule."""
        lo, hi = sorted((ra, rb))
        spans = [(a - CLEAR, b + CLEAR) for r in range(lo + 1, hi) for a, b, _ in self.row_boxes[r]]
        return self._merge(spans + self.ruled(*self.between(ra, rb)))

    def pick(self, merged: list[list[float]], lo: float, hi: float, want: float) -> float | None:
        """A clear x in [lo, hi], the nearest `want`; None when there's none."""
        clear = [x for x in (lo, hi) if _clear(merged, x)]  # and every span's right end:
        clear += [m[1] for m in merged if lo <= m[1] <= hi]  # spans merged never touch
        return min(clear, key=lambda x: (abs(x - want), x)) if clear else None

    def hook(self, b: Box, rb: int) -> float:
        """Where a run down turns into `b` from the left: `STUB` short of it. Where a rule drawn
        there would be too near, left of the rule if its row leaves room, else right of it if
        there is room to turn before the glyph, else where it was, the rule broken there
        (`yielded`)."""
        top = self.row_y[rb] - ROW_GAP / 2
        rules = self.ruled(top, top + PITCH)
        x = want = b.x - STUB
        while near := [lo for lo, hi in rules if lo < x < hi]:
            x = min(near)
        if x == want or self.row_clear(rb, x - CLEAR, b.x, {b.id}):
            return x
        x = want
        while near := [hi for lo, hi in rules if lo < x < hi]:
            x = max(near)
        if x <= b.x - 4:
            return x
        self.yielded.append((want, top, top + PITCH))  # neither: the rule breaks for it
        return want

    def stairs(self, ra: int, rb: int, x: float, xhi: float) -> list[tuple[float, float]] | None:
        """Down (or up) through the rows between, each crossed at the first clear x at or right
        of the last, stepping right along the channel before it: [(channel y, x)] a row, or None
        when a row has no clear x by `xhi`."""
        down = rb > ra
        out = []
        for k in range(ra + 1, rb) if down else range(ra - 1, rb, -1):
            prev = k - 1 if down else k + 1
            spans = [(a - CLEAR, b + CLEAR) for a, b, _ in self.row_boxes[k]]
            spans += self.ruled(*self.between(prev, k + (1 if down else -1)))
            for lo, hi in self._merge(spans):
                if lo <= x < hi:
                    x = hi
            if x > xhi:
                return None
            out.append((self.above(k) if down else self.below(k), x))
        return out

    def route(self, a: Box, b: Box, ra: int, rb: int, late: bool) -> tuple[list[list[float]], list]:
        """An arrow's corners from blocker `a` (in row `ra`, counted over every lane) to `b` (in
        `rb`), and its runs along channels: (the run's first corner, what it shares)."""
        down = rb >= ra
        cs = self.below(ra) if down else self.above(ra)
        ct = cs if rb == ra else (self.above(rb) if rb > ra else self.below(rb))
        if a.due is None:  # out of the tray at its right end, to the gutter
            sx = self.gutter
            head = [[a.x + a.w, a.cy], [sx, a.cy]]
        else:  # out of the glyph, down toward a waiting node level or below, else up
            sx = a.cx
            head = [[sx, a.cy + (GLYPH_R if down else -GLYPH_R)]]
        runs: list = []
        if b.due is None:  # into the tray at its right end, from the gutter
            end = [b.x + b.w + 2, b.cy]
            if a.due is None:
                return [*head, [sx, b.cy], end], runs
            runs.append((1, ("src", a.id, cs)))
            return [*head, [sx, cs], [self.gutter, cs], [self.gutter, b.cy], end], runs
        end = [b.x - 2, b.cy]
        ax = self.hook(b, rb)  # where a hook turns into the waiting node
        if ra == rb:
            if (
                a.due is not None
                and a.x + a.w <= end[0]
                and self.row_clear(ra, a.x + a.w, b.x, {a.id, b.id})
            ):
                return [[a.x + a.w, a.cy], end], runs  # straight, from the title's end
            if a.due is None and self.row_clear(ra, sx, b.x, {b.id}):
                return [*head, end], runs
            n = len(head)
            runs.append((n, ("late", a.id, b.id, cs) if late else ("dst", b.id, cs)))
            return [*head, [sx, cs], [ax, cs], [ax, b.cy], end], runs
        xhi = ax - CORNER
        steps = None
        if sx <= xhi and self.clear_through(ra, rb, sx):  # an L, or a Z down the glyph's column
            x, merged = sx, []
        elif sx <= xhi:  # well dated: as near the blocker's glyph as is clear
            merged = self.blocked(ra, rb)
            x = self.pick(merged, sx, xhi, sx)
            if x is None and (steps := self.stairs(ra, rb, sx, xhi)):
                x = steps[-1][1]
        else:  # late, or the same day: back left of the waiting node
            merged = self.blocked(ra, rb)
            x = self.pick(merged, self.gutter, xhi, xhi)
        if x is None:  # a detour: the nearest clear x either side, the least overshoot
            left = max(
                (e for m in merged for e in m if self.gutter <= e <= sx and _clear(merged, e)),
                default=None,
            )
            right = next((hi for lo, hi in merged if lo <= xhi < hi), xhi)
            x = left if left is not None and sx - left < right - xhi else right
        if steps:
            pts, at = list(head), sx
            for y, xk in steps:
                if xk > at:
                    runs.append(
                        (len(pts), ("src", a.id, y) if at == sx else ("mid", a.id, b.id, y))
                    )
                    pts += [[at, y], [xk, y]]
                    at = xk
        elif x == sx:
            pts = list(head)
        else:
            runs.append((len(head), ("late", a.id, b.id, cs) if late else ("src", a.id, cs)))
            pts = [*head, [sx, cs], [x, cs]]
        if x < b.x and self.row_clear(rb, x - 2, b.x, {b.id}):
            return [*pts, [x, b.cy], end], runs
        runs.append((len(pts), ("late", a.id, b.id, ct) if late else ("dst", b.id, ct)))
        return [*pts, [x, ct], [ax, ct], [ax, b.cy], end], runs


def _bundle(runs: list[tuple[list[list[float]], int, tuple]]) -> None:
    """Spreads the runs along each channel over its tracks (`SLOTS`): runs that share an end
    (the same blocker leaving, the same task entered, or one arrow's own) are one harness on
    one track; each harness takes the first track clear of the others."""
    groups: dict[tuple, list[tuple[list[list[float]], int]]] = defaultdict(list)
    for points, n, key in runs:
        groups[key].append((points, n))
    by_y: dict[float, list] = defaultdict(list)
    for key, members in groups.items():
        lo = min(min(p[n][0], p[n + 1][0]) for p, n in members)
        hi = max(max(p[n][0], p[n + 1][0]) for p, n in members)
        by_y[key[-1]].append((lo, hi, key, members))
    for y in sorted(by_y):
        ends: list[float] = []
        for lo, hi, _, members in sorted(by_y[y], key=lambda g: (g[0], g[1], repr(g[2]))):
            track = next((t for t, end in enumerate(ends) if end + 3 < lo), len(ends))
            if track == len(ends):
                ends.append(hi)
            ends[track] = max(ends[track], hi)
            for points, n in members:
                points[n][1] = points[n + 1][1] = y + SLOTS[track % len(SLOTS)]


def _downs(points: list[list[float]]) -> list[int]:
    """The runs down an arrow's corners make: each run's first corner."""
    return [
        n
        for n in range(len(points) - 1)
        if abs(points[n][0] - points[n + 1][0]) < 0.05
        and abs(points[n][1] - points[n + 1][1]) > 0.05
    ]


def _spread(
    lines: list[list[list[float]]],
    links: list[tuple[int, int]],
    where: dict[int, Box],
    rules: list[tuple[float, float, float]],
    gutter: float,
) -> None:
    """Spreads the runs down that share a column over tracks beside it, as `_bundle`
    spreads the runs along a channel. An arrow's last run down, into its task, is the task's
    harness; its runs out of its blocker (to the first turn past its stub) the blocker's; any
    between its own;
    runs of one harness share a track. A harness meeting another's on its column moves to the
    first track beside it (`BESIDE`) that keeps `CLEAR - 3` from every node, `RULE_CLEAR` from every
    rule, right of the gutter, and its turns turning the same way; a run leaving a glyph stays
    on it. With no such track it stays."""
    harness: dict[tuple, list[tuple[list[list[float]], int]]] = defaultdict(list)
    for k, ((a, b), points) in enumerate(zip(links, lines, strict=True)):
        downs = _downs(points)
        for n in downs:
            key: tuple = ("own", k)
            if n <= (1 if where[a].due is None else 2):  # out of the blocker, to its first turn
                key = ("src", a)
            if n == downs[-1] and (len(downs) > 1 or key[0] == "own"):  # into the task, always
                key = ("dst", b)
            harness[(round(points[n][0], 1), key)].append((points, n))
    columns: dict[float, list] = defaultdict(list)
    for (x, key), members in harness.items():
        lo = min(min(p[n][1], p[n + 1][1]) for p, n in members)
        hi = max(max(p[n][1], p[n + 1][1]) for p, n in members)
        fixed = any(n == 0 and p[0][0] == x for p, n in members)  # leaves a glyph
        columns[x].append((lo, hi, key, members, fixed))
    taken: dict[float, list[tuple[float, float, tuple]]] = defaultdict(list)
    for x, group in columns.items():
        taken[x] += [(lo, hi, key) for lo, hi, key, _, _ in group]
    boxes = sorted((b.x, b.x + b.w, b.y, b.y + ROW_H) for b in where.values())
    starts = [b[0] for b in boxes]
    widest = max((b[1] - b[0] for b in boxes), default=0.0)
    ruled = sorted(rules)
    ruled_x = [r[0] for r in ruled]

    def free(at: float, lo: float, hi: float, key: tuple) -> bool:
        return all(h + 3 < lo or hi + 3 < l_ or k == key for l_, h, k in taken.get(at, ()))

    def near(at: float, lo: float, hi: float) -> bool:  # a rule, or a node, too close
        n = bisect.bisect_left(ruled_x, at - RULE_CLEAR + 1e-9)
        while n < len(ruled) and ruled[n][0] < at + RULE_CLEAR:
            if ruled[n][1] < hi and lo < ruled[n][2]:
                return True
            n += 1
        n = bisect.bisect_left(starts, at + CLEAR - 3) - 1
        while n >= 0 and boxes[n][0] > at - widest - CLEAR:
            _, x2, y1, y2 = boxes[n]
            if at < x2 + CLEAR - 3 and y1 < hi and lo < y2:
                return True
            n -= 1
        return False

    def legal(at: float, lo: float, hi: float, members) -> bool:
        if at < gutter or near(at, lo, hi):
            return False
        for points, n in members:  # the runs either side keep their way and some length
            for m, o in ((n - 1, n), (n + 1, n + 2)):
                if m >= 0 and o < len(points):
                    was = points[o][0] - points[m][0]
                    now = (at if o in (n, n + 1) else points[o][0]) - (
                        at if m in (n, n + 1) else points[m][0]
                    )
                    if was and (now * was <= 0 or abs(now) < 3):
                        return False
        return True

    for x in sorted(columns):
        group = sorted(columns[x], key=lambda g: (not g[4], g[0], g[1], repr(g[2])))
        for lo, hi, key, _, _ in group:  # placed one by one below
            taken[x].remove((lo, hi, key))
        for lo, hi, key, members, fixed in group:
            mine = (lo, hi, key)
            if fixed or free(x, lo, hi, key):
                taken[x].append(mine)
                continue
            for off in BESIDE:
                at = round(x + off, 1)
                if free(at, lo, hi, key) and legal(at, lo, hi, members):
                    for points, n in members:
                        points[n][0] = points[n + 1][0] = at
                    taken[at].append(mine)
                    break
            else:
                taken[x].append(mine)


def _corners(points: Sequence[Sequence[float]], width: float, height: float):
    """An arrow as drawn: its start, each turn rounded (the curve's start, the corner, its end)
    and its end, every point kept inside the canvas and at the one decimal `fmt` prints."""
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

    def at(x: float, y: float) -> tuple[float, float]:
        return float(fmt(x)), float(fmt(y))

    turns = []
    for n in range(1, len(pts) - 1):
        (ax, ay), (bx, by), (cx, cy) = pts[n - 1], pts[n], pts[n + 1]
        la, lc = math.hypot(bx - ax, by - ay), math.hypot(cx - bx, cy - by)
        r = min(CORNER, la / 2, lc / 2)
        start = at(bx - (bx - ax) / la * r, by - (by - ay) / la * r)
        turns.append((start, at(bx, by), at(bx + (cx - bx) / lc * r, by + (cy - by) / lc * r)))
    return at(*pts[0]), turns, at(*pts[-1])


def _draw(points: list[list[float]], width: int, height: int) -> str:
    """A path through the corners, each turn rounded, every point kept inside the canvas."""
    first, turns, last = _corners(points, width, height)
    out = [f"M{fmt(first[0])} {fmt(first[1])}"]
    for (sx, sy), (bx, by), (ex, ey) in turns:
        out.append(f"L{fmt(sx)} {fmt(sy)}Q{fmt(bx)} {fmt(by)} {fmt(ex)} {fmt(ey)}")
    out.append(f"L{fmt(last[0])} {fmt(last[1])}")
    return "".join(out)


def _late(blocker: Item, task: Item) -> bool:
    """The blocker is open and due after the task: a later day, or the same day at a later
    time when both have one. Never with an undated end."""
    if blocker.done or blocker.due is None or task.due is None:
        return False
    if blocker.due != task.due:
        return blocker.due > task.due
    return bool(blocker.time and task.time and blocker.time > task.time)


@dataclass
class _Plan:
    """What every way of choosing rows shares: the tasks, their sizes, the scale and the rules."""

    lanes: Sequence[Lane]
    items: list[Item]
    order: dict[int, int]
    item: dict[int, Item]
    links: list[tuple[int, int]]
    blockers: dict[int, list[int]]
    sized: dict[int, tuple[float, str, bool]]
    scale: Scale
    axis_h: int
    rules: tuple[Rule, ...]


def _plan(lanes: Sequence[Lane], items: Sequence[Item], edges: Iterable[tuple[int, int]],
          today: date) -> _Plan:  # fmt: skip
    known = {lane.key for lane in lanes}
    items = [i for i in items if i.lane in known]
    order = {item.id: n for n, item in enumerate(items)}
    item = {i.id: i for i in items}
    links = sorted({(b, t) for b, t in edges if b != t and b in item and t in item})
    sized = {i.id: node_w(i) for i in items}
    widest_tray = max((sized[i.id][0] for i in items if i.due is None), default=0)
    room = max((sized[i.id][0] for i in items if i.due), default=0)
    named = max((text_w(cut(lane.label, LANE_NAME_W)[0]) for lane in lanes), default=0)
    scale = scale_for(
        (i.due for i in items if i.due), today, max(room, LABEL_W), tray_w(widest_tray, named)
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
    for b, t in links:
        blockers[t].append(b)
    return _Plan(lanes, items, order, item, links, blockers, sized, scale, axis_h, rules)


def _rules(
    plan: _Plan, boxes: list[Box], y: float, leaving: Iterable[tuple[float, float, float]] = ()
) -> list[Rule]:
    """Each rule, drawn down the canvas to `y` but past the rows of the nodes on its day and
    the channels either side, where their arrows enter and leave, and past the whole of each
    run down out of a glyph on its day (`leaving`: x, top, bottom)."""
    leaving = list(leaving)
    rules = []
    for rule in plan.rules:
        gaps = sorted(
            [
                (box.y - ROW_GAP, box.y + ROW_H + ROW_GAP)
                for box in boxes
                if box.due is not None and abs(box.cx - rule.x) < RULE_CLEAR
            ]
            + [(top, end) for x, top, end in leaving if abs(x - rule.x) < RULE_CLEAR]
        )
        spans, top = [], float(AXIS_H)
        for a, b in gaps:
            if a > top:
                spans.append((top, a))
            top = max(top, b)
        if top < y:
            spans.append((top, float(y)))
        rules.append(replace(rule, spans=tuple(spans)))
    return rules


def _place(plan: _Plan, rows: str, today: date) -> tuple[Graph, list[list[list[float]]]]:
    """The graph with each lane's rows chosen by `rows` ("trackfall" or "first-fit"), its arrows
    not yet drawn, and each arrow's corners."""
    scale, sized, order = plan.scale, plan.sized, plan.order
    row_of: dict[int, int] = {}
    lane_rows: dict[str, int] = {}
    for lane in plan.lanes:
        mine = [i for i in plan.items if i.lane == lane.key]
        dated = sorted((i for i in mine if i.due), key=lambda i: (i.due, order[i.id]))
        span, cx = {}, {}
        for i in dated:
            cx[i.id] = scale.x(i.due)
            span[i.id] = (cx[i.id] - GLYPH / 2, cx[i.id] - GLYPH / 2 + sized[i.id][0])
        if rows == "first-fit":
            packed = first_fit([span[i.id] for i in dated])
            lane_slots: list[list[int]] = [[] for _ in range(max(packed, default=-1) + 1)]
            for i, r in zip(dated, packed, strict=True):
                lane_slots[r].append(i.id)
        else:
            local = {
                t: [b for b in bs if b in span] for t, bs in plan.blockers.items() if t in span
            }
            lane_slots = _trackfall(
                dated, span, cx, {t: bs for t, bs in local.items() if bs}, order
            )
        tray = [i.id for i in mine if i.due is None]
        for r, row in enumerate(lane_slots):
            row_of.update(dict.fromkeys(row, r))
        row_of.update({t: n for n, t in enumerate(tray)})
        lane_rows[lane.key] = max(1, len(lane_slots), len(tray))

    boxes: list[Box] = []
    bands = []
    row_y: list[float] = []  # each row's top, counted over every lane
    row_boxes: list[list[tuple[float, float, int]]] = []
    global_row: dict[int, int] = {}
    y = plan.axis_h
    for lane in plan.lanes:
        count = lane_rows[lane.key]
        top = y + HEADER_H
        first = len(row_y)
        for r in range(count):
            row_y.append(top + r * PITCH + ROW_GAP // 2)
            row_boxes.append([])
        mine = [i for i in plan.items if i.lane == lane.key]
        tray = [i for i in mine if i.due is None]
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
            row_boxes[first + r].append((left, left + w, i.id))
            global_row[i.id] = first + r
        height = HEADER_H + count * PITCH
        name = cut(lane.label, LANE_NAME_W)[0]
        bands.append(Band(lane.key, lane.label, y, height, name, text_w(name)))
        y += height
    for spans in row_boxes:
        spans.sort()
    width = scale.x0 + scale.days * scale.ppd

    rules = _rules(plan, boxes, y)
    drawn = [(r.x, a, b) for r in rules for a, b in r.spans]
    router = _Router(row_y, row_boxes, drawn, scale.x0)
    where = {box.id: box for box in boxes}
    lines, runs = [], []
    for b, t in plan.links:
        late = _late(plan.item[b], plan.item[t])
        points, along = router.route(where[b], where[t], global_row[b], global_row[t], late)
        lines.append(points)
        runs += [(points, n, key) for n, key in along]
    _bundle(runs)
    _spread(lines, plan.links, where, drawn, router.gutter)
    leaving = [  # each run down out of a glyph, which a rule on its day breaks for
        (p[0][0], min(p[0][1], p[1][1]), max(p[0][1], p[1][1]))
        for (a, _), p in zip(plan.links, lines, strict=True)
        if where[a].due is not None and abs(p[0][0] - p[1][0]) < 0.05
    ]
    rules = _rules(plan, boxes, y, leaving + router.yielded)
    graph = Graph(
        width=width,
        height=y,
        axis_h=plan.axis_h,
        sizes=Sizes(TITLE_X + TITLE_MAX + 2, ROW_H, GLYPH, HEADER_H, AXIS_H, LABEL_H, TITLE_X),
        scale=scale,
        today_x=scale.x(today),
        ticks=_ticks(scale),
        bands=tuple(bands),
        boxes=tuple(boxes),
        rules=tuple(rules),
        arrows=(),
    )
    return graph, lines


def _drawn(plan: _Plan, graph: Graph, lines: list[list[list[float]]]) -> Graph:
    """The graph with its arrows drawn through their corners."""
    arrows = tuple(
        Arrow(b, t, _draw(points, graph.width, graph.height), _late(plan.item[b], plan.item[t]))
        for (b, t), points in zip(plan.links, lines, strict=True)
    )
    return replace(graph, arrows=arrows)


def layout(
    lanes: Sequence[Lane],
    items: Sequence[Item],
    edges: Iterable[tuple[int, int]],
    today: date,
    *,
    rows: str = "trackfall",
) -> Graph:
    """Every position the graph draws. `items` come in the list's order, which breaks every
    tie; an item in no lane given is left out, and so is an edge with an end not drawn, a
    duplicate or a task waiting on itself, so each arrow is drawn once. The rows are
    trackfall's; `rows="first-fit"` packs them by date alone under the same routing, the
    yardstick the wiring is measured against."""
    plan = _plan(lanes, items, edges, today)
    return _drawn(plan, *_place(plan, rows, today))
