# PLAN — A graph view of a project: its tasks on a timeline, with their dependencies

> **Status:** Signed off 2026-12-03 (foreman), with the amendments in § 5
> **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

The graph is the project's page drawn a third way. The board's `layout` setting gains `"graph"`,
and `list_context` hands the same sorted, grouped, settled top-level rows to a third template.
One pure module, `cairn.web.timeline`, turns those rows, their lanes and their dependencies into
positions, and `graph.html` prints them as one inline SVG. The arrows come from the read that
already counts each row's blockers, so the graph spends no statement the list doesn't. A drag
posts the pane's own due-date edit through the board's shared drop code, so rights, the activity
row and the redraw are the ones that already exist. Four phases, each one cut whole from the end:
a read-only timeline of section lanes, shippable alone; the drag to a date; lanes by the view's
grouping; and the tray's drag.

**Lands first: `board-view`.** This plan is written against its signed-off PLAN and TECH
(`spec/board-view/` at 063c267). The build starts once it is on `main` and rebases onto it; § 2
names each board piece it changes.

## 2. Design

### The setting and the switch (R1)

- `src/cairn/db/views.py`: `LAYOUTS = ("list", "board", "graph")`. `layout(view)`, `reset`, the
  project default and its activity row are the board's, unchanged; `"graph"` is one more value
  the same code accepts (`routes/views.py` `_settings` validates against `LAYOUTS`).
- `components/view_control.html`: the board's List / Board buttons become a loop over `LAYOUTS`
  (List, Board, Graph), each `aria-pressed` while `drawn_as` names it. The Graph button carries
  `view-switch__graph`, which CSS hides below 720 px (R9, Q11). The default button's `hx-vals`
  sends `"layout": "{{ drawn_as }}"`.

### One context, three renderings (R2, R3, R7, R8)

- `src/cairn/web/routes/projects.py` `list_context`: the board's bool `board` becomes
  **`drawn_as`**, the value `views.layout(view)` returns (never the key `layout`, which is the base
  template's). The subtask walk is skipped unless `drawn_as == "list"` (the board already skips
  it). The board's `board_lanes = split(flat_rows, every=True)` becomes **`value_lanes`**,
  computed when the view is grouped and drawn as a board or a graph. The node set is the board's
  card set, `flat_rows`: the list's top-level rows on the same URL, "Show completed" included
  (R3, Q9, Q10).
- `project_page`: settles exactly as for the list (`task=`, `blockers=`, `project=`, `field=`, an
  open pane's asks). Then, only when `drawn_as == "graph"`, it builds the geometry's input from
  the context and calls `timeline.layout(lanes, items, edges, filters.today())`, adding
  `timeline` to the context. That is the one Python branch on the view.
  - `lanes`: `loose` (while it holds a row, the board's Q7) then `sections`, or `value_lanes`
    (P3); each `timeline.Lane(key, label)`, the key stable from what it shows (`s-{sid}`,
    `s-none`, `{group}-{value id|none}`, the board's column ids).
  - `items`: one `timeline.Item(id, lane, due, title, milestone, done)` per row of `flat_rows`,
    in its order, which breaks every tie.
  - `items`: also each row's due time, for lateness on one day (below).
  - `edges`: `(blocker, task)` for each drawn task and each id in its settled `Blockers.ids`
    (below). The module drops the ones with an end not drawn (R4, Q10).
  - `filters.today()` is called through the module, so the goldens' frozen day holds
    (`tests/test_row_html.py:89-91`).
- `templates/projects/list.html`: the board's one branch gains an `elif drawn_as == "graph"`
  that includes `projects/graph.html`. The header, "Show completed" and `data-list-url` stay
  shared, so `redraw` and `_draw` (`routes/tasks.py:220-283`) draw the graph with no change, and
  every change from the pane answers with it (R7).

### The arrows, from the read that counts blockers (R4, R5, R8)

- `src/cairn/db/dependencies.py`: `_BLOCKERS` becomes ungrouped, one row per visible blocker
  `(task_id, blocker_id, done)`, under the same `_SHOWN` rule; `blockers()` counts in Python, and
  `Blockers` gains `ids: frozenset[int] = frozenset()`. Still one statement for any number of
  tasks, still only index searches (research 01 §2). Every page's marks and counts are unchanged
  (prototype: the 86 dependency, milestone, statement and redraw tests pass as they are).
- `project_page` reads each drawn task's settled answer through the `blockers` template global
  itself, `http.blockers({"request": request}, task_id)`: `@pass_context` only tags the function,
  which reads nothing from the context but the request (`http.py:257-272`), so the route gets
  the same lookup and the same `Unsettled` guard with **no change to `http.py`**, a human-gate
  path (adversarial review, § 4a, finding 17). A one-line comment at the call says why; the
  graph's tests render through it, so a change to the global that broke it fails them.
- Why: a read of its own (`between(ids)`, drafted in research 01) is one statement, which makes
  the graph spend 12 where the list spends 11 at 20 and at 200 rows, failing R8. Arrows and
  blocked marks are one fact, "what does this task wait on", so one read serves both.

### The geometry (R2, R3, R4, R5)

`src/cairn/web/timeline.py` (new, pure: `dataclasses`, `datetime`, `math`; no connection, no
request, no markup). Prototyped in [`research/prototype.patch`](research/prototype.patch).

- `layout(lanes, items, edges, today) -> Graph`. Inputs `Lane(key, label)` and `Item(id, lane,
  due, time, title, milestone, done)`; output frozen dataclasses: `Graph(width, height, axis_h,
  scale, today_x, ticks, bands, boxes, rules, arrows)`, `Scale(day0, days, ppd, unit, x0)` with
  `x(day)` and `day(x)`, `Tick(x, label, major)`, `Band(key, label, y, h)`, `Box(id, x, y, cx,
  cy, due, title, cut)`, `Rule(id, x, label, row)`, `Arrow(blocker, task, d, late)`.
- **Scale (Q1):** the span is the earliest and latest due dates drawn and today, with a day's
  margin; `ppd = clamp(1100 // span, 8, 64)` whole pixels; labels by day from 30 px a day, by
  week up to a 182-day span, by month beyond. A day is a column; a node's glyph sits at its
  centre, so `day(x(d)) == d` and the client snaps by `floor`. 2 weeks draw 1,344 px wide, 3
  months about 1,400, a year 3,288 (the floor), three years about 9,100, scrolling (research 03).
  The span and the ticks are computed on day ordinals, padded no further than `date.min` and
  `date.max`, so no stored date (any ISO date `_clean_date` takes, 0001-01-01 to 9999-12-31)
  raises; coordinates print at one decimal (`:.1f`), never in exponent form. A far date draws
  faithfully and makes a wide canvas (review finding 3; § 5).
- **Lanes and packing (R2):** per lane, dated items sorted by (due, list order) are packed into
  rows first-fit, which is optimal for intervals, so no two boxes overlap; undated items stack one
  per row in the lane's tray column, left of `x0`. `boxes` come lane by lane, the tray's first,
  then by date and row, which is the order the template prints and so the Tab order (review
  finding 10). A row is 44 px (R9 by construction, research
  digest 5); a box is 168 px. A lane is its header plus max(1, axis rows, tray rows) rows.
- **Titles (Q5):** cut to a character budget (16 at 168 px) with "…", plus one shared
  `clipPath` as the guard for wide glyphs; the full title is in `<title>` and the accessible name.
- **Milestones (Q3):** a `Rule` at each dated milestone's x, its label cut to the packed width
  and packed into axis rows by the same `_pack`, so close milestones never overprint; at most
  three label rows, and a rule past them draws no label, its `<title>` carrying it (review
  finding 13).
- **Arrows (R4, R5, Q4):** sorted, deduplicated, self-edges and undrawn ends dropped. Four
  shapes, chosen in order: touching the tray (into a tray node at its right end, as tray to tray
  already does, never from the left; review finding 11); forward with room (a cubic from the
  blocker's right end into the waiter's glyph); forward but under the blocker's title (an elbow
  from the glyph); backward or the same day (out, down to the gutter under the waiter's row, and
  back in). Every control point is clamped inside the canvas. `late` = both dated, the blocker
  open, and the blocker due after the task: a later date, or the same date with both due times
  set and the blocker's later (review finding 12); never with a tray end or a done blocker.
- Constants are module-level names, not defaults bound into signatures, so a test can patch one.

### The template (R2–R5, R9)

`templates/projects/graph.html` (new) prints the `Graph` and nothing else decides:

- `<div class="graph" id="graph" data-today-x=…>` (the scrolling wrapper; its stable id keeps
  `scrollLeft` across the morph, research 02 §1) holding one `<svg width height viewBox
  data-x0 data-ppd data-day0 data-drop-path="">`, and `<p class="graph-note">` (R9's note: "This
  project's view is Graph, which needs a wider screen", with a button posting `layout=list` as
  the switch does, Q11; review finding 16).
- `<defs>`: the arrowhead `<marker>` and the title `clipPath`.
- The axis: ticks and labels, quiet vertical grid lines at major ticks down every lane, today's
  line, and each milestone rule with its label (Q3).
- Each band: a quiet background, the tray's column, and its header as SVG `<text>` (sign-off
  amendment 2, GOAL Q-H): the section's or value's name as `lane_value.html` names it, cut by the
  titles' character budget, the full name in a `<title>`; an option or a team draws its colour as
  a swatch `<rect>` by class beside it (R2).
- Arrows before nodes, each `<path id="dep-{b}-{t}" class="graph__arrow[ is-late]" d=…
  marker-end=…>` with a `<title>`; a late one says "{blocker} is due after {task}, which waits
  on it" (R5, by dash and text, not colour alone).
- Nodes lane by lane, each lane's in a `<g role="group" aria-label="{lane}">`. Each node:
  `<g id="task-{id}" class="graph__node[ is-done]" data-task-id data-due data-cx
  [data-drag] transform="translate(x y)">` around one SVG `<a href="/t/{id}" hx-get
  hx-target="#pane" hx-push-url aria-label="{title}, due {date} | no due date[, overdue],
  {assignee | unassigned}, {done|open}[, blocked by N open tasks | N of M done]">` (Q5 names the
  assignee; review finding 9).
- **Everything inside the `<svg>` is SVG.** An HTML element there (a `<span>` from
  `task_marks.html` or `check.html`) makes the HTML parser leave SVG for every later node, which
  regex-based tests and the goldens can't see (review finding 2). So the node draws its own
  shapes, sharing only label strings with the row: a transparent 168 × 44 hit rect
  (`fill: transparent`, so it takes pointer events); the glyph as a `<circle>` or, for a
  milestone, a rotated `<rect>`, open or done by class; the cut `<text>` title; the blocked
  mark as an SVG `<path>` (the row's hourglass), or the milestone's "done/total" as `<text>`;
  and, on an open overdue node, its `relative_date` as `<text>` in the overdue style after the
  title, as the row shows it (R5, review finding 7). There is no HTML inside the `<svg>` at
  all. A test parses each page with the standard library's `html.parser` and fails on any
  non-SVG tag between `<svg` and `</svg>`.
- `data-drag` is drawn only where `can_edit(id, "task")` (R6). A focus ring by class on
  `a:focus-visible`.
- The tray's `<rect class="graph__tray" data-drop-path="" data-drop-values='{"due_date": ""}'>`
  per lane (P4).
- An empty project's graph draws one lane and a one-line state pointing to List, as the board's.

### The drag (R6, R7)

- **Shared with the board** (its PLAN § Drag, amendment 2), in `cairn.js`: one function
  `drop(item, target, extra, putBack)` that posts `/t/{item.dataset.taskId}` plus the target's
  `data-drop-path`, with its `data-drop-values` and `extra`, and calls `putBack()` when the answer
  is a refusal or an error (`htmx:afterRequest`, `successful: false`; the 403's reason is already
  toasted). On a refusal it also lands a redraw held through the drag: today `dropHeld(sent)`
  drops the held redraw whenever a drop was sent (`cairn.js:636-640`), so a refused drop would
  lose a change the pane or another person made meanwhile (review finding 5). The held redraw is
  kept until the drop answers, and landed if it was refused; one fix for the list, the board and
  the graph. The board's `onEnd` calls it with Sortable's item and list; the graph calls it with a
  node and the `<svg>` or the tray. If the board lands the same logic under another name or
  shape, this cycle adopts the board's and only adds the `extra` argument. Either way there is one
  drop path. A target "takes a drop" when it `hasAttribute("data-drop-path")`; the graph's is
  the empty string.
- **Held redraws:** `put()` holds while `dragging()`, which is `Sortable.dragged || pointerDrag`
  (`cairn.js:463` reads `Sortable.dragged` alone today). The graph sets `pointerDrag` past the
  threshold, clears it at the drop, and lands a held redraw through `dropHeld(sent)` as `onEnd`
  does (R7).
- **The graph's pointer drag** (about 60 lines, its own small section of `cairn.js`): on a
  `pointerdown` on `[data-drag]` from a mouse or a pen (Q-T, ruled (A)), wait for 4 px of
  movement, then
  capture the pointer and move the node by whole days. **The glyph snaps, not the pointer**
  (review finding 1): `dx` is the pointer's travel since `pointerdown`, and the day is
  `day0 + floor((cx + dx − x0) / ppd)` in UTC, `cx` the node's glyph centre from its `data-cx`;
  so a node grabbed by the end of its title and wiggled lands on its own day and sends nothing.
  A `<text class="graph__when">` shows the date it would take. On release: the same day sends
  nothing; another day calls `drop(node, svg, {due_date}, putBack)`. Below `x0` (P4) the target
  is the tray and the values are its `{"due_date": ""}`. Escape cancels and puts the node back
  before the pane's Escape runs. A capture-phase `click` listener swallows the click a drag ends
  with, so a drag never opens the pane, and a still click still does (research 02 §4).
- `markCurrent` reads `.task-row, .card, .graph__node`; on the wrapper's first sight (an
  expando), `scrollLeft` brings `data-today-x` into view.
- **The sideways scroll is kept as a date, not a number** (review finding 6): a change that moves
  the earliest or latest date moves `day0` (and can change `ppd`), so a kept `scrollLeft` would
  slide the view. Before `put` swaps a page holding `#graph`, it reads the date at the canvas's
  left edge from the old `data-x0`, `data-ppd` and `data-day0`; after the swap it sets
  `scrollLeft` to that date's x on the new scale.
- The server: the drop is `POST /t/{id}` with `due_date`, `update_task` unchanged. `due_date` is
  in `CONTENT` (`routes/tasks.py:419`), so `require_changes` asks `Action.TASK` alone, in any
  lane (GOAL Q2); it logs `due_date` by `activity.task_edits`, as the pane's date field does, and
  a cleared date clears the due time (`db/tasks.py:449-450`). A forced post without the right is
  the existing 403 naming the rule.

### Phone and the page (R9)

- `cairn.css`, a graph section: the wrapper is the board's recipe (`overflow-x: auto`,
  `overscroll-behavior-x: contain`, the view's edges, room for the pane at ≥ 1100 px), capped at
  the viewport's height below the header and scrolling both ways inside it, so the sideways
  scrollbar is in view however tall the graph (review finding 15); the `<svg>` has
  `max-width: none`, so no rule can scale it and break the snap; colours by
  class from the theme's tokens, light and dark; arrows quiet, late arrows dashed and full
  strength; a node's own arrows lifted while it is hovered or focused (one class the script
  toggles, since CSS can't join a node to its arrows by id).
- `@media (max-width: 719.98px)`: the wrapper and the switch's Graph button hide, and the note
  shows; at ≥ 720 px the reverse. The same breakpoint as `listWide`. `display: none` also takes
  the nodes out of the tab order.

### Design fit

- **Seam:** `list_context` and the view store with the board's `drawn_as`, the blocked-count read
  in `cairn.db.dependencies`, the pane's due-date route, and the board's shared drop in
  `cairn.js`.
- **Adds:** one concept, a timeline's geometry (`cairn.web.timeline`), pure and tested alone; and
  one value, `"graph"`, of the board's setting.
- **Cost:** about 230 lines of Python (the module ~200, the context ~30), 140 of templates, 100
  of CSS and 110 of JS, ~580 in all; tests, goldens and spec apart.
- **Case analyses:** the board's `if board` becomes one three-way branch on the setting itself
  (`list.html`, `project_page`'s one call). The drop doesn't grow a graph case: the target and
  its values are data the server draws. Lanes are the board's lanes. No analysis grows.
- **Deleted:** the board's bool `board` and `board_lanes` (renamed, one name per idea); the
  grouped `_BLOCKERS` (one read now answers counts and ends); `put()`'s Sortable-only drag test.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `LAYOUTS` gains `"graph"`; the switch loops over it; the board's store, default, reset and activity unchanged; Graph hidden below 720 px |
| R2 | `timeline.layout`: scale, ticks, today, bands from the board's lanes (sections in P1, `value_lanes` in P3), tray, first-fit packing; `foreignObject` headers from `lane_value.html` |
| R3 | `flat_rows` as nodes; the node's `<a hx-get>` opener, glyph, cut title, marks and accessible name; milestone rules; "Show completed" from the URL |
| R4 | arrows from `Blockers.ids` ∩ drawn, sorted, once each; no arrow for an end not drawn |
| R5 | the blocked mark and count from `blockers`; `Arrow.late` dashed with its `<title>`; `is-overdue` |
| R6 | `data-drag` from `can_edit(id, "task")`; the pointer drag; `drop()` posting `POST /t/{id}` `due_date`; put back on refusal; the tray (P4) |
| R7 | `redraw` → `project_page` unchanged; `#graph` and stable ids kept by the morph; `dragging()` holds a redraw through a drag |
| R8 | the list's one `settle`; the arrows from the blocked-count read (no new statement); subtask walk skipped |
| R9 | the note and the Graph button by media query at 720 px; the canvas scrolls inside `#graph`; 44 px rows and hit rects |
| R10 | `tests/browser/graph.py`, step 25 |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research (intent) and again against this design.

- **§ 1 Visibility.** No new read of tasks: the nodes are the list's rows from
  `tasks.for_project` behind `project_or_404`. The arrows come from `_BLOCKERS`, whose `_SHOWN`
  keeps a blocker only while it is live and visible, and both ends must be drawn, so a hidden
  task never appears as a node, an arrow or a count (`task-dependencies` R4). The drag's route
  checks visibility first (`task_or_404`).
- **§ 2 Editing and the activity log.** The drag posts `update_task`, which asks the rule
  (`require_changes`, `Action.TASK`) and logs in its transaction; no new unsafe route. `data-drag`
  is drawn from a settled answer. The person's own layout is a view setting (no right, no
  activity); the project default is the board's, with its row. § 2's list of a view's parts
  names "List, Board or Graph" in the same commit.
- **§ 3 Database.** No migration; `view_personal` holds any value. `_BLOCKERS` changes shape,
  not rule, and keeps its plan (index searches, research 01 §2).
- **§ 4 Auth (`web/http.py`).** Untouched: the route calls the existing `blockers` global.
  No change to CSRF, sessions or settling; the drop's `htmx.ajax` carries the body's CSRF header
  (research 02 §3, probed).
- **§ 7 MCP / API.** Untouched: `get_task` reads `dependencies.of_task`, not `blockers`;
  `Blockers` keeps `done`, `total` and `open`.
- **§ 8 Interface.** The page loads by itself and redraws through `redraw` from its URL and the
  store, with no origin case. One set of templates; the graph is wide-only by the maintainer's
  ruling (GOAL, Earlier contracts), and below 720 px the note and the list serve. Nothing only by
  hover: hovering lifts arrows, but each arrow has its `<title>` and each node its accessible
  name; a node opens by click or Enter, and its date changes in the pane without a drag. 44 px
  targets. No new static file, so nothing new for the service worker.
- **§ 9 Tests.** Made-up people only; the smoke step binds 127.0.0.1:8805; goldens rewritten in a
  commit of their own.
- **High-blast-radius paths:** none. Not `http.py` (finding 17 removed the accessor this
  draft had there), `editing.py`, visibility, migrations or `mcp.py`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | — | — |

Empty. The draft had one row, a public accessor in `web/http.py` (a human-gate path) for the
settled blockers; the review showed the route can call the existing `blockers` global, so the
row went. Each other choice that could have been a row was taken the by-construction way: the
arrows come from the read that counts blockers, not a read beside it; the drop's target and
values are data the server draws, not a graph case in the drop code; the lanes are the board's.

## 4. Rabbit holes (resolved)

- **Does R8 allow a read for the arrows?** No: the list spends 11 statements with nothing the
  graph can always skip. The arrows come from the blocked-count read instead, one fact read once
  ([`research/01-server-seam.md`](research/01-server-seam.md) §2; prototype).
- **Does the morph keep SVG, and the canvas's scroll?** Yes, with stable ids, in Chromium and
  WebKit ([`research/02-client-drag-morph.md`](research/02-client-drag-morph.md) §1).
- **Can a click open a node and a drag not?** Capture only past 4 px, and swallow the drag's
  click (02 §4, probed).
- **Does htmx open an SVG `<a>`?** Yes; its navigation is cancelled, and Enter works (02 §5).
- **How tall at scale?** 300 tasks on twelve weeks draw about 1,400 × 3,550 px; 0.9 ms to lay
  out, ~118 KB raw and ~12 KB gzipped printed plainly, against the list's 739 KB / 29 KB
  ([`research/03-geometry.md`](research/03-geometry.md); prototype). Jinja's printing cost is
  measured by the bench in P1.
- **Snap agreement.** A node at its column's centre and a `floor` on the client give
  `day(x(d)) == d` exactly (03; prototype's round-trip test).
- **Collisions with cycles in flight.** The board owns the view store, `list_context`, the
  switch and `onEnd`; this cycle rebases onto it. `held-search-choices` rewrites `cairn.js`'s
  search section (not `put` or the drop); `row-meta-order` touches the row's CSS; the graph's CSS
  is its own section. `safari-and-touch` takes smoke step 23 / 8803 and the board 24 / 8804; the
  graph takes 25 / 8805.
- **Adversarial design review:** § 4a.

### 4a. Adversarial design review

A fresh reviewer read only GOAL and the drafted design (2026-12-03), checked its claims against
the code at 37280ac, the board's design and the prototype, and returned 17 findings. Each
changed the design or a risk:

1. HIGH, R6: the drag snapped the pointer, not the glyph; a node grabbed by its title and
   wiggled would post a date days away. → the glyph snaps (`data-cx` + the pointer's travel);
   the smoke grabs a title's far end, moves 5 px and expects no POST.
2. HIGH, R3/R5: the row's marks and tick are HTML `<span>`s; one inside `<svg>` drops every
   later node out of SVG, unseen by regex tests. → SVG-only node parts sharing label strings; a
   test fails on any non-SVG tag in the `<svg>` outside `foreignObject`.
3. MEDIUM, R2: a due date of 9999-12-31 or 0001-01-01 raised `OverflowError` in the prototype,
   a 500 for every Graph viewer. → ordinal arithmetic clamped at `date.min`/`date.max`, `:.1f`
   coordinates, those dates in `test_timeline`.
4. MEDIUM, R8: "graph ≤ list" hides a new statement while a row is open; per-edge or per-lane
   reads hide when edges or lanes don't grow. → graph == list with no open row, ≤ with one; the
   20/200 test scales rows, dependencies (late ones too) and lanes together.
5. MEDIUM, R6/R7: a refused drop discarded a held redraw. → held until the drop answers, landed
   on a refusal, in the shared drop.
6. MEDIUM, R7: `scrollLeft` kept as a number slides the view when `day0` moves. → kept as a date.
7. MEDIUM, R5: under Q5 a node shows no date, so "shows its date as the list's overdue one"
   wasn't met. → an open overdue node draws its relative date in the overdue style, and its
   name says "overdue".
8. MEDIUM, R6: tablets are in scope at ≥ 720 px; mouse-and-pen only is a narrowing, and a hold
   to drag (option C) keeps one-finger scroll. → Q-T at the sign-off with (C) (§ 5).
9. LOW/MEDIUM, R3: the accessible name lacked the assignee Q5 names. → added.
10. LOW, R3/Q8: Tab order in list order jumps between lanes on a grouped graph. → nodes printed
    lane by lane in date order, each lane a labelled group.
11. LOW, R4: arrows into the tray had control points far off-canvas. → enter a tray node at its
    right end; control points clamped; a test that every path stays inside the canvas.
12. LOW, R5: two tasks due the same day with times. → late compares the time when both have one.
13. LOW: milestone labels uncut and uncapped in the prototype. → cut to width, three rows.
14. LOW: `filters.today()` called through its module (frozen in goldens); the tray takes
    `data-drop-path=""`; the hit rect `fill: transparent`; the `<svg>` `max-width: none`. → all in
    § 2.
15. LOW, R9: a 3,500 px tall wrapper puts its sideways scrollbar off-screen. → the wrapper is
    capped at the viewport's height and scrolls both ways.
16. LOW, R1: a phone whose stored view is Graph shows no pressed button. → the note names Graph
    as the project's view.
17. The deviation row: `http.blockers` is a `@pass_context` function that reads only the
    request, so the route can call it with no change to `http.py`. → row removed (§ 3).

Also from the review, for the tests: the oracle checks placement as well as ids (each node's
lane from `task_home.section_id` or the field's value, and its date as
`day0 + floor((cx − x0) / ppd) == due_date`, read from the drawn `data-*`, which also exercises
the client's snap formula on the server), and the "hidden blocker" case asserts the count, since
a hidden task is never drawn.

Claims the reviewer confirmed: `due_date` asks `Action.TASK` alone; the pane's date field posts
`due_date` alone to `/t/{id}`, so a drop writes the same rows and keeps the due time; the folded
`_BLOCKERS` equals the old counts (the primary key makes `total == len(ids)`) and stays one
statement with one caller; settled blockers cost no statement to read again; the subtask walk
reads nothing with no row open; `filters.today()` and the client's snap are both UTC; `put()`
reads `Sortable.dragged` alone; `listWide` is 720 px; the prototype's properties hold, and an
empty, all-undated or single-task project lays out.

## 5. Risks & open questions

- **Sign-off (2026-12-03, foreman): approved, with two amendments.**
  1. **Q-T ruled (A):** the drag answers a mouse or a pen only (`pointerType` test; no
     `touch-action` rule), and a tablet changes the date in the pane. GOAL R6 is amended; (C) is
     the seed `issues/graph-touch-drag.md`, which P4's gate checks with the other seeds.
  2. **Lane headers as SVG `<text>`,** not a `foreignObject` (GOAL Q-H): § 2 above. The "no HTML
     inside the `<svg>`" test is absolute, and the WebKit `foreignObject` risk is gone.
- **Q-T as it went to the sign-off** (kept for the record): Chromium honours `touch-action` only
  on the `<svg>` or its wrapper, not on a node (research 02 §4, probed), so a finger that drags a
  node at once costs tablets their one-finger scroll of the canvas. The graph draws at ≥ 720 px
  whatever the pointer, so tablets are in R6's scope; any answer but a touch drag amends R6.
  - **(C) recommended:** touch drags after a hold of about 300 ms (Sortable's
    `delayOnTouchOnly` approach: a non-passive `touchmove` cancels scrolling only once the hold
    has fired); a quick swipe still scrolls, a tap still opens the node. About 25 more lines in
    the drag; the smoke can't drive a real touch, so its first real check is a tablet at the
    gate and the WebKit touch step of `safari-and-touch`. R6 unchanged.
  - (A) mouse and pen only: a finger scrolls and opens a node, and the date changes in the pane.
    The least code, and the board's phone did the same, but it amends R6 ("with a mouse or a
    pen") and the board's tablets do drag.
  - (B) touch drags at once, with `touch-action: pan-y pinch-zoom` on the `<svg>`: the canvas
    then scrolls sideways only by its scrollbar or two fingers. R6 unchanged.
- **Rebase onto the board.** This cycle renames the board's `board` and `board_lanes` in its first
  commit and adopts its shared drop under whatever name it lands. GOAL Related materials 7 names
  the board's `task_marks.html` macros for the node's marks; the node shares their label strings
  only, since their HTML can't sit inside an `<svg>` (§ 4a, finding 2). If the board's P3 (value
  columns) is cut to `board-value-columns`, `value_lanes` doesn't exist, and this plan's P3 is cut
  with it to the seed `issues/graph-value-lanes.md` (TECH P3).
- **Height.** At 300 tasks a graph is ~3,500 px tall, scrolled inside its capped wrapper; the
  axis is at the top only, with grid lines down every lane. A sticky axis needs a second SVG; not
  in this cycle. The human check in P1 judges it on the bench's project.
- **A far date makes a wide canvas.** A typo'd year (2099) draws about 210,000 px wide at the
  floor; 9999-12-31 draws tens of millions of px, past what browsers lay out. It no longer raises
  (finding 3), but it isn't pretty. Inputs built to break a bound are outside the GOAL's workload
  (Q13); the pane fixes the date, and a person sees the stray node at once.
- **Dense cross-lane arrows** stay a thicket at 150 random edges whatever the router does; arrows
  are quiet and a node's own lift on hover or focus. No obstacle routing.
- *(The WebKit `foreignObject` risk this draft carried is gone: the lane headers are SVG text,
  sign-off amendment 2.)*
- **The character budget** is a guess at the font's average width; the clip guards wide titles.
- **Changing `_BLOCKERS`** touches every page's blocked marks and counts; the existing count tests
  cover it unchanged (prototype), and rows returned grow from blocked tasks to edges.

## 6. Verification strategy

- **pytest:**
  - `tests/test_timeline.py` (new, pure): seeded random workloads (Hypothesis isn't a dependency):
    no two boxes overlap and tray boxes end before `x0`; `x` strictly increasing and `day(x(d))
    == d`, also half a column either side; the drawn arrows are exactly the input edges with
    both ends drawn, once; every path's coordinates inside the canvas; `late` exactly as Q4 and
    finding 12 say; deterministic, edges in any order; boxes in lane, then date order; the scale
    table (2 weeks, 3 months, a year, three years); an empty project, all undated, one task;
    0001-01-01 and 9999-12-31 lay out without raising and print no exponent; milestone labels
    cut and capped at three rows; the module imports nothing from `cairn`.
  - `tests/test_graph_view.py` (new): the setting (Graph kept per person, default with one
    activity row, Reset, unknown 400, view-only may pick it); **an oracle from the database
    alone**, not `list_context` (the board's review finding 7): the nodes are the project's live
    top-level tasks the list shows on the URL; the arrows are the `dependency` rows with both
    ends among them, read straight from SQL; late ones by their dates and completion; nodes in
    their sections' lanes, undated in the tray; the drawn SVG's `task-{id}` and `dep-{b}-{t}` ids
    must equal the oracle's, and each node's placement too: its lane from `task_home.section_id`
    (or the field's value), and `day0 + floor((cx − x0) / ppd)` from the drawn `data-*` equal to
    its due date. A blocker in a project the viewer can't see counts in the mark only for those
    who can see it (the count, since it is never drawn). A subtask's dependency draws no arrow and
    counts. No non-SVG tag inside the `<svg>`.
  - `Blockers.ids` in `tests/test_dependencies.py`: the ids equal the visible, live blockers.
  - Statements: `PAGES["graph"]` in `tests/test_row_rights.py` (2 vs 40 rows, with dates and
    dependencies among them); `tests/test_redraw.py`'s 20/200 test with a drag in place of a
    tick, scaling rows, dependencies (late ones included) and, grouped by a person field, lanes
    together; `tests/test_group_view.py:651` parametrized with `"graph"`, with graph total ==
    list total when no row is open and ≤ when one is (review finding 4).
  - Parity: `tests/test_redraw.py`'s walk with `graph-sectioned` (manual, pane open) and, in P3,
    `graph-grouped` (Stage, sorted, `?completed=1`); a guard skipping row-only changes; changes:
    set the date in the pane, add and remove a blocker in the pane, tick in the pane, (P2) drag a
    node posting what it draws, and the same date set in the pane gives the same page; (P4) into
    and out of the tray.
  - Goldens: `project-graph.tom` (and `project-graph-stage.tom` in P3) in `tests/test_row_html.py`,
    which also checks every drawn control against the settled answers.
- **The bench** (`tests/bench/redraw.py`): `build()` gives five in six rows a date over twelve
  weeks and adds ~150 dependencies (earlier → later, some late) on both trees; a graph section
  prints load and drag p50, p95 and bytes beside the list's, and on a tree without the graph says
  so. The base tree is rerun for the baseline. The maintainer judges the numbers at the gate
  (GOAL Q13).
- **Browser:** `tests/browser/graph.py`, step 25 on 127.0.0.1:8805, under the smoke lock: switch
  to Graph, reload, it holds; an arrow found by its accessible name, a late one dashed; Enter on a
  node opens `#pane .detail`; (P2) drag a node three days, exactly one `POST /t/\d+` answered 200,
  reload, the date holds and the pane's history names it; a still click still opens the pane; a
  stale page's drag answered 403 puts the node back; a node grabbed at the far end of its title
  and moved 5 px sends no POST; a view-only person's nodes have no `data-drag`; (P4) drag into
  the tray and out; at 375 px the note shows, Graph isn't offered, `step10.no_sideways` holds;
  `--shots` light and dark; `step10.taken()` empty; no console error.
- **What no gate can see** (a human checklist item in each phase): whether the graph reads at a
  glance in the screenshots, light and dark (lane headers, arrow density, labels, the tray), on
  the fixtures and on the bench's 300 tasks; how the drag feels with a mouse; a WebKit run of the
  step (CI, `safari-and-touch`'s job).

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
