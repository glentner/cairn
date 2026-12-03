# Research 03 — The geometry module

> Plan-step brief for `graph-view`. Proven on a stdlib-only lab prototype (outside the repo,
> removed after); the sketches below are its essentials.

## Where it lives

`src/cairn/db/` helpers (`ordering`, `grouping`, `widths`) all take a connection. The pure,
connection-free helpers live in `src/cairn/web/` (`filters.py`). The geometry is a drawing
concern with no SQL, so: **`cairn.web.timeline`**, importing only `dataclasses`, `datetime`,
`math`. `list_context` builds its input from the rows and lanes it already holds; the template
prints its output and joins each box to its row by id for the marks (`task_marks.html`). It adds
a module, so `docs/architecture.md`'s map moves in the same commit.

## Inputs and outputs

```python
@dataclass(frozen=True)
class Lane:  key: str; label: str
@dataclass(frozen=True)
class Item:  id: int; lane: str; due: date | None; title: str; milestone: bool; done: bool

def layout(lanes: Sequence[Lane], items: Sequence[Item],
           edges: Iterable[tuple[int, int]], today: date) -> Graph
```

`items` come in the list's order (sort, then section); that order breaks every tie. `edges` are
`(blocker_id, task_id)`; an edge with an end not in `items` is dropped here (Q10), duplicates and
self-edges too, so "every drawn edge once" is the module's guarantee, not the caller's.

```python
Graph(width, height, axis_h, tray_w, x0, day0, px_per_day, unit,   # unit: day|week|month
      ticks: tuple[Tick(x, label, major)], bands: tuple[Band(key, label, y, h)],
      boxes: tuple[Box(id, x, y, cx, cy, day, title, cut)],          # in items' order
      rules: tuple[Rule(id, x, label, row)], today_x,
      arrows: tuple[Arrow(blocker, task, d, late)])
Scale(day0, days, px_per_day, unit, x0):  x(day) -> float;  day(x) -> date
```

The drag needs only `x0`, `px_per_day` and `day0` as `data-` attributes on the `<svg>`; the
client computes `day0 + floor((x - x0) / px_per_day)` and `x < x0` means the tray (Q7).

## Scale (Q1)

A day is a column `[x0 + i·ppd, x0 + (i+1)·ppd)`; a node's glyph sits at the column's **centre**,
so `day(x(d)) == d` exactly and a pointer anywhere in the column snaps to it. `ppd` is a whole
number, so goldens print without float noise.

```python
first, last = min(dates + [today]), max(dates + [today])
core = (last - first).days + 2                 # one day of margin on the left
ppd  = clamp(TARGET // core, FLOOR, CEIL)      # TARGET 1100, FLOOR 8, CEIL 64
unit = "day" if ppd >= 30 else "week" if core <= 182 else "month"
days = core + ceil(NODE_W / ppd)               # right pad: the last box fits
width = x0 + days * ppd                        # x0 = tray width
```

Ticks: day unit, every day (label the day number, the month on the 1st and the first tick;
Mondays major); week unit, Mondays ("Dec 7"); month unit, the 1st ("Feb", "Jan 2027" major).

| Span | px/day | unit | axis px | canvas px (with tray) | ticks |
|---|---|---|---|---|---|
| 2 weeks | 64 (ceiling) | day | 1,152 | 1,344 | 18 |
| 3 months | 11 | week | 1,188 | 1,380 | 15 |
| 1 year | 8 (floor) | month | 3,096 | 3,288 | 12 |
| 3 years | 8 (floor) | month | 8,936 | 9,128 | 36 |

Spans up to about 4½ months fit ~1,400 px; beyond, the floor holds and the canvas scrolls
(Q1); the template scrolls `today_x` into view on load.

## Lane packing

A box is `NODE_W × ROW_H`, its left edge at `x(d) − GLYPH/2`: the glyph centred on the date,
the title to its right. Per lane, dated items sort by `(due, list index)`; then greedy first-fit
in order of left edge, which for intervals is optimal (rows = the deepest overlap):

```python
def pack(lefts, width):          # lefts ascending
    ends, rows = [], []
    for left in lefts:
        r = next((r for r, end in enumerate(ends) if end <= left), len(ends))
        if r == len(ends): ends.append(0)
        ends[r] = left + width + GAP; rows.append(r)
    return rows
```

Undated items stack one per row in the lane's tray column (`x = TRAY_PAD`), in list order.
Lane height = `HEADER_H + max(1, axis rows, tray rows) · ROW_H`. The tray box ends at
`x0 − TRAY_PAD`, and the first day's box starts no further left than `x0 − GLYPH/2 + ppd/2`,
so the tray never overlaps the axis. The same `pack` stacks the milestone rule labels into axis
rows, so `axis_h` grows by one label row per overlap. Without that, two milestones a few days
apart overprint each other at the axis (seen in the lab).

## Cutting titles

**Recommend a character budget plus one shared `clipPath`, with the full title in `<title>` and
the accessible name.** The server can't measure text. `BUDGET = (NODE_W − GLYPH − 6 − 28) //
7.2` (13 px Nunito, a wide average; 28 px left for the blocked mark or the milestone count) gives
16 characters at `NODE_W = 168`, cut on a character with "…". The guard is one
`<clipPath id=…><rect width=NODE_W height=ROW_H/></clipPath>` in `<defs>`, referenced by every
node's `<g transform="translate(x y)">`. `userSpaceOnUse` resolves in each group's own
translated space, so one clip serves all nodes and wide glyphs (CJK, emoji) never spill.
`textLength` squashes glyphs and reads badly; a `clipPath` alone cuts mid-letter with no "…".
Translating each group also keeps the node's own coordinates constant, which shrinks the bytes.

## Arrows

All arrows end on the waiting node's glyph from the left (`cx − GLYPH/2 − 2`), with one
`<marker>` and `orient="auto"`. There are four shapes, chosen in this order:

1. **Into the tray:** from the blocker's glyph leftward to the tray box's right end, as a cubic.
   A tray end is never late (Q10).
2. **Forward with room:** from the blocker box's right end, if the waiter's glyph is at least
   `2·GAP` further right (or further right at all, in the same row):
   `M sx sy C sx+k sy, ex−k ey, ex ey`, `k = min(dx/2, 40)`.
3. **Forward but under the blocker's title:** an elbow out of the blocker glyph's bottom (or
   top, if the waiter's row is above): `M cx cy±9 C cx ey, ex−k ey, ex ey`. Without this shape,
   44% of the workload's edges fell to shape 4. With it, 17% do, and every late arrow is among
   them.
4. **Backward or the same day** (every late arrow, and done blockers due after the task): a loop
   from the box's right end down to the gutter under the waiter's row and back in:
   `M sx sy C sx+40 sy, sx+40 yb, mx yb C ex−40 yb, ex−40 ey, ex ey`, where `yb` = the bottom
   of the waiter's row.

The lab didn't handle one case: tray to tray. It needs a short loop out to the right of the
tray. There is no obstacle avoidance. Late = blocker not done, both dated, `blocker.due >
task.due`.

At 150 edges, local edges (same lane, days apart) read well. The random cross-lane edges in the
workload are a thicket that no simple router fixes. Draw arrows quiet (thin, low opacity), and
lift a node's own arrows on hover and focus. That takes one class toggled by the drag script,
since CSS can't relate a node to its arrows by id. Late arrows stay full strength and dashed.

## Scale proof (lab, 300 tasks)

The workload: 3 lanes, due dates from today−14 to today+70, one in six undated, 15% done, a
milestone every 50 tasks, 150 edges (12% reversed, 8% into the tray).

| | value |
|---|---|
| `layout` compute, median of 20 | **0.94 ms** |
| plain f-string printer, median of 20 | 0.83 ms (Jinja macros will cost more; measure in the bench) |
| SVG, raw / gzip 6 | **133,790 B / 12,483 B** (list page: 739,258 / 29,073) |
| canvas | 1,380 × 3,348 px (ppd 12, week unit, 14 ticks) |
| rows per lane | 22 / 29 / 22, at a 12-day box over ~1.2 tasks a day |
| arrows | 150 drawn, 15 late, 25 loops, 12 into the tray |

The rows are what make the canvas tall. Node width and row pitch trade like this:

| NODE_W × ROW_H | budget | canvas | rows |
|---|---|---|---|
| 168 × 44 | 16 | 1,380 × 3,348 | 22/29/22 |
| 168 × 32 | 16 | 1,380 × 2,472 | same |
| 200 × 32 | 20 | 1,448 × 2,760 | 26/32/24 |
| 136 × 32 | 11 | 1,324 × 2,088 | 19/23/19 |

## Tests

Hypothesis is **not** a dev dependency (`pyproject.toml` has httpx, playwright, pytest and
ruff). Seeded `random` loops in plain pytest cover the properties without a new pin. Pin these:

- **No overlap:** boxes sorted by `(y, x)`, and in each row `p.x + NODE_W ≤ q.x`. Tray boxes
  end before `x0`.
- **Monotone:** `x(d)` is strictly increasing. Snap round trip: `day(x(d)) == d`,
  `day(x(d) ± (ppd/2 − ε)) == d`, across the span and past both ends.
- **Every edge once:** the set of drawn edges equals the input edges with both ends drawn, no
  duplicates, no self-edges.
- **Late:** set exactly when the blocker is not done, both ends are dated, and the blocker is
  due after the task. Never set with a tray end or a done blocker.
- **Deterministic:** the same input gives an equal `Graph`, which compares equal as frozen
  dataclasses. Shuffling `edges` changes nothing.
- **Scale table:** the four spans above give their ppd, unit and width; an empty project
  (today only) draws a lane of height `HEADER_H + ROW_H`.

Keep the module constants plain, not defaults bound into function signatures. A test that
patches `NODE_W` should move `TRAY_W` with it; the lab tripped on exactly that.

## Recommendations for PLAN

- **Module:** `cairn.web.timeline`, pure. Public: `Lane`, `Item`, `layout(lanes, items, edges,
  today) -> Graph`, `Scale` with `x` and `day`, and the output dataclasses. `pack`, `ticks`,
  `cut` and `arrow` are private but tested through `layout`.
- **Constants:** `TARGET = 1100`, `FLOOR = 8`, `CEIL = 64`, `DAY_SCALE = 30`,
  `WEEK_SPAN = 182`, `NODE_W = 168`, `ROW_H = 44`, `GLYPH = 16`, `GAP = 8`, `HEADER_H = 32`,
  `TRAY_PAD = 12`, `CHAR_W = 7.2`, `BEND = 40`. Choose the row pitch with the foreman:
  - 44 meets R9's 44 px coarse-pointer target with no pointer sniffing, since the server can't
    tell the pointer and the hit area must not overlap a neighbour.
  - 32 cuts the canvas by a quarter, but needs a taller hit target on coarse pointers, and that
    is CSS the geometry can't see.
- **Printer:** each node is one `<a>` or `<g tabindex=0 role="link">` wrapped in a `translate`,
  with the shared clip and `<title>`. The `<marker>` goes in `<defs>` once. The SVG's `data-x0`,
  `data-ppd` and `data-day0` feed the drag.

## Risks

- **Height, not width, is the cost at scale.** About 3,300 px at 300 tasks on 12 weeks. It's
  calm row by row, but it's long; lanes past the first are below the fold.
- **The character budget is a guess at Nunito's average width.** Wide titles lean on the clip.
  Narrow ones leave slack.
- **Random dense cross-lane dependencies are illegible** whatever the router does. The
  hover-lift is the mitigation; obstacle routing is out of appetite.
- **Jinja printing cost is unmeasured.** 300 macro calls could be several ms. Print nodes with a
  small loop, not per-node `task_marks` macros where avoidable.
- **Milestone labels add axis rows.** Many close milestones push the lanes down. Cap the label
  rows (say 3) and rely on the rule's `<title>` past that.
