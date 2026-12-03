# Review: graph-view

## Cycle 1: blind, at 6dc298e (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against 8c4515d, with `spec/` excluded.

It ran the gate (pytest exit 0, 1,391 test cases, 1 skipped for want of `systemd-analyze`) and the
smoke alone under the lock (25 of 25, step 25 with 14 checks). It probed geometry over 300 random
layouts and spans from one day to 9999-12-31, statement parity with the list at 20 and 200 tasks
for two people and three groupings, real drags in a browser (mouse, pen, finger, a refused drop
with a held redraw, an archived project), widths 719 and 720, and screens at 1440 and 1024 in
light and dark. It planted 22 Python mutants and 6 script mutants. Evidence is in
`.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED | `cairn.js` `GRAPH_DRAG_PX`, `graphDay` | At the floor scale (8 px a day) the 4 px drag threshold is half a day, so a 5 px wiggle on a click moves the date a day and swallows the click. Any span over about 110 days is affected. |
| F2 | MEDIUM, coverage | `graph.html`, the blocked mark's `waits.open` | Mutant M21 (`waits.open` → `waits.total`) survives: no test has a task whose only blockers are done (R5). |
| F3 | MEDIUM, coverage | `cairn.js` pointerdown, `node.dataset.cx` | Mutant J2 (the day from the pointer, not the glyph) survives step 25; the reviewer's probe kills it (R6, "the day under the glyph"). |
| F4 | HIGH, CONFIRMED | `AGENTS.md` § Invariants 8 and 2 | § 8 says every width from the start, with no record of the graph's ruled wide-only exception; § 2 says `blockers` settles counts only, but it now carries the arrows too. |
| F5 | LOW, CONFIRMED | `routes/views.py` 6, 9, 100 | Docstrings still say "List or Board". |
| L1 | MEDIUM, legibility | `timeline._arrow`, backward branch | A late loop's return run lies on the waiting row's overdue date and strikes it through; two late loops into one lane share the gutter for about 1000 px. |
| L2 | LOW, legibility | arrows under unfilled nodes | Arrows run straight through nodes and titles they don't join, so A→C reads as A→B→C. |
| L3 | LOW, legibility | `_arrow`, `sx = a.x + NODE_W` | Arrows leave the 168 px box's end, not the title's: from short titles they start in empty space. |
| L4 | LOW, legibility | `_ticks`, by day | At 30 to 40 px a day the axis labels collide ("Nov 2829"). |
| L5 | LOW, legibility | `CHAR_W`, `TITLE_PAD` | A 16-character title budget cuts most titles, so two "Usability test …" nodes can't be told apart. |

Also observed, out of scope: a single task due 9999-12-31 draws a canvas 23 million px wide and a
15 MB page (`tasks._clean_date` takes any ISO date). Coverage notes: M7 (the day scale's boundary
at exactly 30 px) is unpinned; J1 (the touch exclusion) is equivalent in Chromium on a scrolling
canvas; J6 (a tray node let go in the tray stays displaced until the next redraw) is visual only.

**Requirements.** R1–R10 met, with F1 and F3 against R6 and F2 against R5's pin. R8: graph load
p50 15.0 ms / 324 KB against the list's 43.4 ms / 800 KB; drag p50 16.1 ms.

**Scope.** None beyond the GOAL.

## Foreman ruling (2026-12-03)

Changes requested. One remediation, R1, carries the findings and the maintainer's layout ruling of
the same day (the GOAL's R11 and its Clarification):

- **F1, by construction:** a press that moves less than one day's width (and never less than
  4 px) is a click, at every scale; past it, the drag snaps by the glyph. Pin it at the floor scale
  in `tests.browser.graph`: a 5 px wiggle opens the pane and sends nothing; a drag of three days
  sends three days.
- **F2:** a test with an open, non-milestone task whose only blockers are done: no blocked mark,
  no "blocked by". M21 killed.
- **F3:** the reviewer's probe goes into `tests.browser.graph`: grabbed by the title's end at the
  floor scale and dragged three days, the date sent is the glyph's day plus three. J2 killed.
- **F4:** § Invariants 8 records the graph's wide-only exception (below 720 px, a note and a link
  to the list), and § 2 says `blockers` also carries the arrows' ends.
- **F5:** the docstrings say List, Board or Graph.
- **L1, L2, L3, L5:** folded into R11, below: they are the wiring's look, and are fixed as one
  layout, not one by one.
- **L4:** tick labels never overlap at any scale: a label is drawn only where it fits, by its
  measured width. Pinned by a geometry test over the scales.
- **M7:** pin the day scale's boundary at exactly 30 px.
- **Far dates:** the seed `issues/graph-far-dates.md` (`status: unshaped`) with its `ROADMAP.md`
  entry; not fixed here.
- J1 and J6 stand as noted.

**R11, the wiring (the maintainer, 2026-12-03).** Each lane's rows are chosen for the arrows, not
first-fit by date alone. Chains whose dates allow sit on one row; rows are ordered to reduce
crossings; arrows leave a node at its title's end and enter at its glyph, run in the gaps between
rows and never through a node they don't join, and late loops keep off the date line and apart.
A node's width follows its title up to a cap, so short titles don't strand their arrows and long
ones cut later. x stays the due date; lanes keep their order; R2's no-overlap holds. The geometry
module stays pure, and the R8 bench reports the layout's cost beside the list. Measured on fixed
fixtures and the bench's 300 tasks: crossings and straight chain links before and after, and
screens at 1440 and 1024, light and dark, before and after.

## Cycle 2: builder, at d2603aa (2026-12-03)

Remediation R1, after merging `origin/main` (#40: the touch step is 25 on 8803, so the graph's
step is 26 on 8805, in the second WebKit half, "18-26"; `tests.shards` ok).

| ID | What changed | Evidence |
|---|---|---|
| F1 | `cairn.js`: a press is a drag only once it moves `max(4 px, ppd)`; short of that it is a click at every scale. `.graph__node a` gets `-webkit-user-drag: none`: WebKit began a native link drag a few px into a press and then sent no click. | Red first: with the old 4 px threshold the new `floor-scale` check fails (a 5 px wiggle at 8 px a day opens nothing). The `still` check now wiggles a day less 2 px and expects the pane, no post. Step 26 passes in Chromium and WebKit; without the CSS rule it fails in WebKit only. |
| F2 | `test_a_task_whose_blockers_are_all_done_shows_no_blocked_mark`: an open task waiting on two done tasks has no `graph__blocked` and no "blocked by"; one open blocker more and both show. The mark is now chosen in `graph_mark` (`routes/projects.py`) so the node's width keeps room for it. | M21 (`waits.open` → `waits.total`) killed in the template's name and in `graph_mark`. |
| F3 | `floor-scale` in `tests.browser.graph`: on Long Haul (8 px a day) a node grabbed by its title's end, more than ten days right of its glyph, and dragged three days posts the glyph's day plus three, and redraws there. | J2 (the day from the pointer) killed: it posts twelve days later. |
| F4 | AGENTS.md § 8 records the graph's ruled wide-only exception (below 720 px the canvas and the switch's Graph button hide, a note links back to the list); § 2 says `blockers` also carries the arrows' ends (`graph_of`). | Read. |
| F5 | `routes/views.py` module and `reset_view` docstrings say List, Board or Graph. | Read. |
| L1, L2, L3, L5 | R11, below. | Below. |
| L4 | `_ticks` labels the first tick and month starts first, then the rest left to right, each only where its measured width (`text_w`) clears every label already placed. | `test_tick_labels_never_overlap` over 18 spans, 1 day to 3000 (64 px a day to 8): no overlap, the first tick and every month start labelled. A mutant drawing every label is killed. |
| M7 | `test_the_day_scale_starts_at_exactly_thirty_pixels_a_day`: 30 px → day, 29 → week. | M7 (`>=` → `>`) killed. |
| Far dates | `issues/graph-far-dates.md` (`status: unshaped`) and its ROADMAP.md Part IV entry. Not fixed. | Read. |

**R11, the wiring.** All in `timeline.py`, still pure (imports: `bisect`, `collections`,
`dataclasses`, `datetime`, `math`).
- **Rows.** Per lane, a task continues the track of a blocker in the lane that is still a
  track's last and ends a gap before it starts (`_tracks`). Whole tracks are packed first-fit.
  Then `_order` sorts each lane's rows and its tray by the barycentre of what their arrows join,
  four passes down and up the lanes, with ties by place. Lanes keep their order, x stays the due
  date, and the no-overlap test holds for both modes over 20 seeds.
- **Widths.** A node's width is its measured title (`text_w`, a per-character em table erring
  1.15 wide; Nunito/SF measured up to 1.07 in Chromium and WebKit), capped at 232 px (about 30
  characters), plus 28 px for a mark or 8 px without one. The tray is as wide as its widest
  node.
- **Routing.** An arrow leaves a node at its title's end and enters the glyph; into a tray node
  it enters at the node's right end. Straight when it stays in its row and nothing lies between.
  Otherwise: a 6 px stub, along the channel beside its row (`ROW_GAP` 12 px between rows), down
  or up a corridor kept 8 px clear of every node in the rows between and of the lane names,
  along the channel beside the waiting row, and in. Runs sharing a stretch of a channel take
  separate tracks (`_slots`), with corners rounded 5 px.
- **What remains.** The routing is orthogonal but greedy, and it doesn't minimise crossings
  between arrows. The dense fixture improves only slightly. Rows are taller (56 px pitch instead
  of 44), so the bench's canvas grows from 2386 to 3770 px high.

Measured by `tests/test_timeline_wiring.py`, which asserts as drawn ≤ first-fit crossings and no
node run through on every plan (`uv run python -m tests.test_timeline_wiring` prints the table).
Crossings are pairs of arrows with no task in common whose paths meet. The cycle-1 module is
6dc298e's, run on the same plans.

| Plan | Crossings: cycle 1 / first-fit / as drawn | Straight links | Nodes run through |
|---|---|---|---|
| fan-in to a milestone (6) | 0 / 0 / 0 | 3 / 1 / 1 | 7 / 0 / 0 |
| two interleaved chains (6) | 0 / 5 / 0 | 6 / 0 / 6 | 0 / 0 / 0 |
| diamond (4) | 0 / 0 / 0 | 2 / 2 / 2 | 1 / 0 / 0 |
| cross-lane chain (4) | 0 / 0 / 0 | 0 / 0 / 0 | 1 / 0 / 0 |
| review's dense plan (17) | 27 / 25 / 24 | 7 / 2 / 2 | 24 / 0 / 0 |
| bench, 300 tasks (157) | 1000 / 946 / 364 | 6 / 1 / 41 | 1062 / 0 / 0 |

Cycle 1's straight links ran through the nodes between their ends. Its interleaved chains were
straight only because its fixed 168 px nodes forced alternate rows.

Mutants killed: the chaining off (the two chains share a row), the ordering off (the row joining
the lane above drawn below the row joining the lane below), corridors off (a node run through), the
tracks off (two late loops on one height), the start not at the title's end, and the mark's
room off.

**Bench** (R8, 300 tasks, 157 dependencies, p50 raw): graph load 18.8 ms / 343 KB (cycle 1:
14.8 ms / 324 KB); drag 19.6 ms; the layout alone 4.5 ms (cycle 1: 1.2 ms); the list's load
43.2 ms / 800 KB beside them.

**Screens:** `.local/graph-view/shots/r1/`, the review's dense plan `before-` (906c9c0) and
`after-` at 1440 and 1024 in light and dark, plus each canvas whole.

**Gate:** ruff check and format clean; pytest exit 0 (no failures, 1 skipped); step 26 alone in
Chromium and in WebKit; full smoke alone under the lock, 26 of 26 (step 26 with 15 checks).
