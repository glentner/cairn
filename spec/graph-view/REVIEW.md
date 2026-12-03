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

## Cycle 3: blind, at 3db6b6f (2026-12-03)

A fresh reviewer worked from the GOAL (with R11), the rubric, the mutation guide and the diff
against 906c9c0. Gate: ruff; pytest exit 0 (1 skipped); the smoke alone under the lock, 26 of 26.
It re-measured R11 with its own path parser on the repo's plans, the bench, a realistic
well-dated plan of 34 tasks ("plan A": chains and fan-ins into three milestones, every blocker
due before what it blocks) and 200 random plans like it; it drove the drag threshold in Chromium
and WebKit at 8 and 64 px a day, measured stability under one-day moves and one added
dependency, and planted 19 mutants (15 killed). Evidence is in `.local/review2/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F-1 | MEDIUM, CONFIRMED | `timeline._tracks`, `_order` | R11's bound fails on the common case: plan A draws 34 crossings against first-fit's 24, and 15 of 200 random realistic plans cross more. The test's fixtures and the bench pass, so the gate holds only on friendly inputs. |
| F-2 | LOW, coverage | `routes/projects.py` `graph_mark` | Mutant W12 (drop `completed_at is None`) survives: no test draws a done task with an open blocker. |
| F-3 | LOW, PLAUSIBLE | `timeline._route` | Arrows into and out of the tray anchor at the tray node's right end, which R11's wording doesn't allow for. |
| D-1 | design | `graph.html`, `graph_mark` | The blocked-or-count choice is made twice: in `graph_mark` and in the template's accessible name. |
| L1 | MEDIUM | the anchor rule | On plan A, 31 of 41 arrows end left of where they start: titles are 6 to 16 days wide and links 4 to 6, so a link leaves at the title's end, drops, runs back under its own title and enters. 7 of 41 are straight. |
| L2 | MEDIUM | `_order` | F-1 as drawn: Design's chain climbs from bottom left to top right. |
| L3 | MEDIUM | `corridor` | 13 arrows on plan A run over 40 px past both ends (worst 292 px, down the tray column across two lanes). |
| L4 | LOW–MEDIUM | `SLOTS` | Unrelated arrows share runs: 8 pairs on plan A (3 under first-fit), 189 on the bench. |
| L5 | OK | late arrows | Red, dashed, on their own tracks and clear of dates in both themes. |
| L6 | MEDIUM, CONFIRMED | `cairn.js` initial scroll | The graph always opens scrolled to put today a third in, even when today is in view at 0, cutting the tray and lane names (73 px at 1440 and 129 px at 1024 on the dense plan); on long plans nothing keeps lane names in view. |
| L7 | LOW | the today line | Runs through titles and dates; still legible. |
| S-1 | MEDIUM, legibility | `_order` over all lanes | A small change re-sorts rows anywhere: on the bench, one added dependency moves 112 unrelated nodes (p50). R7 holds; the look is "at random". |

F1 (the click threshold) and its WebKit companion hold at both scales in both engines, each
guarded by step 26. R1–R10 hold. Bench: graph load 18.6 ms / 343 KB p50 against the list's
43.9 ms / 800 KB; layout alone 4.6 ms.

## Foreman ruling (2026-12-03)

Changes requested. The wiring is the second finding of its class (cycle 1's L1–L3, now L1–L4,
F-1 and S-1), so it is not patched again: the layout steps back to a construction that is clean
by design, chosen from a short spike that draws candidates side by side on plan A, the dense
plan and the bench, with the numbers above, before the next build. The rule the spike starts
from: a well-dated link should never run leftward, so its wire is x-monotone by construction.

Fixed in the same remediation, whatever the spike picks:

- **F-1:** R11's bound is met by construction on every input (the layout is never worse than
  first-fit by date), with plan A and the reviewer's random plans in the test.
- **F-2:** a test with a done task and an open blocker, Show completed on. W12 killed.
- **F-3:** R11's wording gains the tray: a tray node is entered and left at its right end.
- **D-1:** the template reads the mark `graph_mark` chose.
- **L6:** the graph opens at the left edge when today is in view there, else with today a third
  in; long plans keep each lane's name in view.
- **S-1:** a change in one lane reorders no other lane's rows except through its own links.
- L5 and L7 stand.

**The spike (2026-12-03).** Six constructions drawn and measured side by side (report and shots in
`.local/graph-view/spike/`). Taken: "trackfall" (C4). On plan A it draws 18 crossings against
first-fit's 24 and the wired layout's 34, 33 of 41 well-dated arrows run left to right (7 before),
14 wires double back (68), and one added dependency moves at most 6 other nodes (13). It is
taller (896 → 1456 px on plan A). The GOAL's R11 is amended and a Clarification records the
construction. Build R2 implements it from the spike's spec, with the fixes above, and:
- the crossing count is a sweep line, so the guard's second layout keeps the bench's layout cost
  near today's; the bench reports it beside the list for the maintainer's timing call;
- a milestone's dotted rule starts below its own row, so no wire runs along it.

## Cycle 4: builder, at 1eeec54 (2026-12-03)

Remediation R2: the wiring rebuilt as the spike's "trackfall", with review 2's fixes. All layout
work is in `timeline.py`, still pure (imports: `bisect`, `collections`, `dataclasses`,
`datetime`, `itertools`, `math`); `_order` and its all-lane sweeps are gone.

| ID | What changed | Evidence |
|---|---|---|
| F-1 | The guard: when the trackfall rows cross anything, the same routing over first-fit rows is laid out too, and kept if it crosses fewer (`crossings`, the count R11 names, as drawn). Never worse than first-fit, on any input. | `test_random_plans_…` (50 seeded plans like plan A) and every named plan, plan A ("realistic") included: as drawn ≤ first-fit, none run through. Guard off: killed (random plan 6). |
| F-2 | `test_a_done_task_with_an_open_blocker_shows_no_blocked_mark`, Show completed on. | W12 (drop `completed_at is None`) killed. |
| F-3 | Tray nodes are left and entered at their right end through the gutter (R11 amended). | `test_a_tray_node_is_left_and_entered_at_its_right_end`; starting a tray arrow at the glyph killed. |
| D-1 | The node's accessible name reads `box.mark`, the mark `graph_mark` chose. | W12 is now killed by the name and the glyph alike. |
| L6 | The graph opens at scrollLeft 0 when today is in view there, else with today a third in. Lane names move into a later SVG group over the grid, on their lane's ground, translated by `--graph-left`, which cairn.js sets from the scroll and again after each redraw (a morph drops the style). Still no HTML inside the `<svg>`. | Step 26: at 1440 and 1024 the concert opens at 0 (at 1024 today is past a third, so the old rule would scroll); on Long Haul the names stay in view when opened on today, scrolled 400 px on, and after a drag's redraw. Three JS mutants (the old opening rule, no follow on scroll, no follow after a redraw) killed. |
| S-1 | Rows from in-lane links only, so the all-lane barycentre is gone. | `test_a_link_added_in_one_lane_moves_no_other_lanes_rows`: one link inside each of plan A's lanes moves no other lane's row. |

**Trackfall, as built.** Per lane, dated tasks by due date then list order; a task with one
in-lane blocker continues its track where the link runs straight, a fan-in starts its own. Each
track is placed by its head's date below its well-dated in-lane blockers, on the first row where
it fits and every link into it can be an L (the blocker's column clear through the rows
between, its row clear from the column to the head); else the first row below that fits; with no
such blocker, the first fitting row from the top. The spec's L reservations were built, then
measured inert (identical layouts on all named plans and 300 random ones): tracks go in head
order, so no later track starts left of an earlier head and none can reach back into an L. They
were removed; two fixtures pin the L choice and its fallback (both mutants killed). Routing,
first shape that fits: straight from the title's end on one clear row, L, Z or hook, stairs,
detour, late, tray via the gutter; channel runs bundled by `(src|dst|mid|late, …, y)` over the
slots. A vertical run on a milestone's x moves 3 px aside, its start kept on the glyph's edge,
so no wire lies on a dotted rule (`test_no_wire_runs_along_a_milestones_rule`; off: killed).

**The count.** `crossings` is a sweep across x over the drawn geometry: runs across, runs down,
and each rounded turn as the 8-step curve the test flattens, from the printed coordinates, with
touching included. It equals the test's pairwise oracle on every named plan and 20 random plans
on both rowings (`test_the_count_the_layout_keeps_by_is_the_count_as_drawn`), and on 200 more
outside the suite. Counting corner polylines instead was cheaper but disagreed with the drawn
count (seed 193: 27 against 24), which let the guard keep a worse layout.

Measured with review 2's `measure` (its path parser), first-fit under the same router → as
drawn, 3db6b6f then this commit; "mono" is the well-dated arrows that never run leftward.

| Plan | Crossings | Straight | Through | Strangers sharing | Doubling back | >40 px past | Mono | Height |
|---|---|---|---|---|---|---|---|---|
| fan-in | 0 → 0 | 1 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 6/6 → 6/6 | 230 → 286 |
| interleaved | 0 → 0 | 6 → 6 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 6/6 → 6/6 | 180 → 180 |
| diamond | 0 → 0 | 2 → 1 | 0 → 0 | 0 → 0 | 2 → 0 | 0 → 0 | 3/4 → 4/4 | 236 → 292 |
| cross-lane | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 4/4 → 4/4 | 412 → 412 |
| dense (first-fit now 29) | 24 → 29 | 2 → 2 | 0 → 0 | 0 → 1 | 16 → 1 | 2 → 2 | 2/10 → 9/10 | 486 → 486 |
| plan A (first-fit now 32) | 34 → 18 | 7 → 4 | 0 → 0 | 8 → 2 | 68 → 14 | 13 → 6 | 7/41 → 33/41 | 896 → 1456 |
| bench 300 (first-fit now 1074) | 364 → 1026 | 41 → 22 | 0 → 0 | 189 → 450 | 24 → 17 | 22 → 44 | 43/53 → 45/53 | 3770 → 3658 |
| bench, marks (first-fit 1329) | 422 → 1049 | 42 → 22 | 0 → 0 | 171 → 453 | 22 → 20 | 34 → 40 | 44/53 → 44/53 | 3938 → 3714 |

50 random plans (seeds 1000–1049, review 2's generator): worse than first-fit 2 → 0; crossings
in all 1379 → 1287 (first-fit 2103 → 1569, the glyph anchor helping it too). Stability, other
nodes changing row (p50/max): plan A date ±1 0/8 → 0/4, plan A one added link 2/13 → 0/6;
bench date ±1 55/271 → 1/182, bench one added link 130/197 → 0/34. The bench's ~180 maxima are
moves of the first or last date, which rescale the axis. As the spike said: dense crosses more
(cross-lane links that in-lane rows can't help; trackfall ties first-fit there), and so does
the bench (its 364 came from the all-lane sweeps S-1 rules out); both are still at or under
first-fit with the same router.

**Bench** (R8, 300 tasks, 157 dependencies, p50 raw): graph load 18.8 → 46.0 ms / 343 → 346 KB;
drag 19.6 → 47.8 ms; the layout alone 4.5 → 30.3 ms (p95 68.7); the list's load 43.4 ms /
800 KB beside them. Not under the ~10 ms asked: on the bench, trackfall places in 3.6 ms,
first-fit in 2.8, drawing takes 2.4, and the two exact counts 9.4 and 11.9 ms. Both rowings cross
about a thousand times there, so the guard always runs; each count builds 650 to 800 turns and
sweeps 2,500 to 3,000 events in pure Python, a few microseconds each. The
sweep took the count from 15.5 ms to 9.4. Without the guard the layout is about 6.5 ms; plan A's
is 2.8 ms (0.9 before). Timing is the maintainer's call.

**Screens:** `.local/graph-view/shots/r2/`: plan A and the dense plan at 1440 and 1024, light and
dark, each canvas whole, and each scrolled 500 px at 1024 (the lane names ride along); every view
opened at scrollLeft 0. The spike's leftovers, by eye: the two Design wires into later lanes
(Gather requirements → Data model, Write user stories → Draft the launch plan) still detour
through the tray gutter, since Build's first rows close their blockers' columns; and Icon set →
Design sign-off still loops right to the audit's end and back. Both are as the spike drew them,
not changed. Design sign-off's drop no longer runs on its rule (3 px aside).

**Gate:** ruff check and format clean; pytest exit 0; step 26 alone in Chromium and in WebKit;
full smoke alone under the lock, 26 of 26 (step 26 with 15 checks).

## Cycle 5: blind, at 8a703a4 (2026-12-03)

A fresh reviewer worked from the GOAL (R11 amended), the rubric, the mutation guide and the diff
against c6c1d02, with the earlier reviews' harnesses. Gate: ruff; pytest exit 0 (1 skipped); the
Chromium smoke alone under the lock, 26 of 26. It re-measured R11 on the fixtures, plan A, a new
realistic plan of four lanes ("plan C"), 200 random plans of two shapes, 600 any-input plans and
the bench; checked the sweep counter against its own pairwise count on 1,200 drawings (all
agree); drove the pinned names and the opening scroll in Chromium and WebKit at 1440 and 1024;
profiled the layout; and planted 28 mutants (25 killed). Evidence is in `.local/review3/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | HIGH, CONFIRMED | `cairn.js` opening scroll | The new rule compares today with `clientWidth`, ignoring the box's left padding and the pane over its right 480 px: today opens off screen on 6 of 18 spans with the pane closed, and under the pane in every case with it open. |
| F2 | HIGH, CONFIRMED, ruling | `timeline.py` guard | The global guard keeps first-fit on about a quarter of random plans (and on plan C), breaking R11's shape (links step up; a fan-in sits above its blockers) and its locality (123 of 1,500 one-link changes moved another lane's rows, up to 15 nodes). |
| F3 | MEDIUM, CONFIRMED | `_off_rules` | Runs 1 px from a milestone's rule aren't moved (10 of 201 random plans, the bench); runs moved sit 3 px off and read as a doubled rule. The test covers seeds 0–9 only. |
| F4 | MEDIUM, CONFIRMED | vertical runs | Vertical runs are never spread: detours and tray links stack on one x (plan A: two arrows share 500 px down the tray gutter; bench 454 stranger pairs). |
| F5 | MEDIUM, coverage | tests | Survivors: B3 (the harness unpinned), R4 (runs down ignore lane names), G2 (a tie goes to first-fit), J3 (step 26's scroll check is hollow: Long Haul opens at its maximum scroll). K2 and K4 probably equivalent. |
| F6 | CRITICAL (§ Invariants 9), process | 1eeec54, d2603aa | Goldens rewritten in the same commit as the code, a second time. |
| F7 | LOW, CONFIRMED | `cairn.js` `put` | Chromium shows the lane names at x=0 for 1–3 frames after a redraw until `follow()` restores `--graph-left`. |
| L1 | legibility | routing | Well-dated arrows detour left through the tray gutter: plan A 2, plan C 1, bench 37. |
| L2 | legibility | routing | Overshoot and doubling back: plan A 8 and 8. |
| L5 | legibility | layer order | When scrolled, wires pass over the pinned lane names (3 arrows on a 120-task plan). |

Clean throughout: no loops, no arrow through a node, no node off its date, no overlap, on every
plan. Bench (host under load): graph load p50 44.4 ms against the list's 44.1; layout alone
30.5 ms, of which the guard's two counts are 22.1 and trackfall alone 6.3.

## Foreman ruling (2026-12-03)

Changes requested; one remediation, R3.

- **F2, by construction:** the global guard goes. Trackfall is drawn alone, which keeps R11's
  shape and lane locality on every input and returns the layout to about 6 ms. The crossing bound
  becomes an aggregate (the GOAL's R11 and the Clarification "No global guard"): fewer than
  first-fit summed over a seeded set of realistic random plans, and on plan A. The counter stays
  as a test helper. G2 falls with the guard. The S-1 test runs over the seeded set, not plan A
  alone.
- **F1:** the opening scroll measures the visible width (less the padding and, when open, the
  pane). Pinned in step 26 with a plan whose today sits near the right edge, pane closed and open.
- **F3, by construction:** a milestone's rule is an occupied column to the router: no vertical run
  within 6 px of it. The test runs over the seeded set.
- **F4, by construction:** vertical runs are spread over tracks as channel runs are; runs share a
  track only within a harness (a shared end).
- **F5:** pin the harness (B3); vertical runs keep clear of lane names (R4); step 26's scroll check
  scrolls from where it can move (J3).
- **F6:** goldens in a commit of their own, by pathspec, in this round and every one after; the
  branch is squash-merged, so earlier commits stand.
- **F7:** set `--graph-left` in `put` as the redraw lands.
- **L5:** lane names draw above the arrows and below the nodes.
- **L1 and L2:** where a cross-lane link would detour left through the gutter, the router tries a
  left-to-right path through the columns right of the blocker first. If it can't be done cleanly
  in this round, they stand as named for the maintainer's check.

## Cycle 6: builder, at b7fedd0 (2026-12-03)

Remediation R3, per the ruling. `timeline.py` is still pure; it counts nothing now. The sweep
and its pairwise reference moved to `tests/sweep.py`, a test helper off the render path.

| ID | What changed | Evidence |
|---|---|---|
| F2 | The guard is gone: trackfall is drawn alone; `rows="first-fit"` stays as the tests' yardstick. | Aggregate bound: the seeded set (50 plans like plan A) crosses 1418 against first-fit's 1728, plan A 23 against 44 (`test_the_seeded_random_plans_…`, `test_the_realistic_plan_…`). Shape over plan A and the seeded set: no in-lane link steps up, a task waiting on several sits below them all. Locality over the seeded set: three added in-lane links per plan, marks redrawn, move no other lane's rows. Sweep equals pairwise on every named plan and 20 random ones, both rowings. |
| F1 | The opening scroll measures what is seen: the box's width less its scrollbar and padding, or, with the pane over it, up to the pane's left edge. Today in view (8 px inside) opens at 0, else a third in. | Step 26: a "Near the Edge" plan, today inside `clientWidth` but past the seen width, shows today with the pane closed and left of the pane with it open. Old rule: killed. |
| F3 | A rule is an occupied column: no run down within 6 px of it where it is drawn. It is drawn in spans broken at the rows of the tasks due its day and the channels either side, where their arrows leave and enter (so a milestone's own drop is not "on" its rule). Hooks into a task move left off a rule when the row allows. `_off_rules` and `RULE_OFF` are gone. | `test_no_run_down_comes_within_six_pixels_…` over plan A, dense, the bench and the seeded set. Router rule check off, hook off: killed. |
| F4 | Runs down are spread over tracks like channel runs: grouped by column and harness (one blocker leaving, one task entering, else alone), and a second harness moves 3, 6, 9 or 12 px aside where that keeps clear of rules, boxes and the gutter. | Stranger pairs sharing a run (down / across): plan A 2/2 → 0/0, plan C 3/3 → 0/0, seeded 177/2 → 8/2, bench 453/3 → 132/3. `test_arrows_with_no_task_in_common_share_no_run` on every named plan but the bench. Spread off: killed. |
| F5 | B3: `test_arrows_into_one_task_meet_in_one_harness` (one hook line per task and side, plan A, dense, bench, seeded set). R4: the tray widens so the gutter is clear of the longest lane name; `test_runs_down_keep_clear_of_the_lane_names`. J3: step 26 scrolls Long Haul from 0 and asserts the box moved 400 px, names at the frame's left edge. | B3, R4 (tray ignoring names) and J3 (no scroll listener): killed. |
| F6 | Code (b7fedd0), goldens (68614d2, `tests/golden/` alone) and this note are three commits. | `git show --stat`. |
| F7 | `put()` sets `--graph-left` as the redraw lands, right after the shown canvas is placed. | Step 26's after-redraw check; no frame-level test. |
| L5 | Lane names drawn after the arrows, before the nodes. | Golden diff; shots. |
| L1/L2 | Detour-left candidates are floored at the gutter, so a right detour is tried first. | Gutter detours: plan A 2 → 0, plan C 1 → 0, bench 37 → 26. L2 unchanged (plan A doubling back 8, overshoot 8): a monotone path is impossible where a row between closes every column from the blocker to the task, and stairs already take the leftmost one. Stands for the maintainer's check. |

Review 3's `metrics3.measure` and the sweep, 3db6b6f / 8a703a4 / this commit. Cross is the
drawn count (first-fit beside it); shared is stranger pairs overlapping more than 2 px;
gutter is well-dated arrows left of day 0; on rule is review 3's measure (within 1 px of a
rule's x anywhere), which counts the drops of a rule's own tasks where it is now broken.

| Plan | Cross (first-fit) | Shared | Gutter | Back / past | On rule | Mono |
|---|---|---|---|---|---|---|
| fixtures (4) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 1, 1 / 0 / 0 | 0 / 0 / 0 | 19/20 / 20/20 / 20/20 |
| dense | 24 (25) / 29 (29) / 27 (27) | 0 / 1 / 0 | 0 / 2 / 1 | 8, 2 / 1, 2 / 1, 2 | 0 / 0 / 1 | 2 / 9 / 9 of 10 |
| plan A | 34 (24) / 18 (32) / 23 (44) | 8 / 2 / 0 | 2 / 2 / 0 | 34, 15 / 8, 8 / 8, 8 | 0 / 0 / 4 | 7 / 32 / 32 of 41 |
| plan C | 20 (20) / 17 (17) / 30 (21) | 3 / 3 / 0 | 0 / 1 / 0 | 28, 5 / 12, 11 / 9, 9 | 0 / 0 / 3 | 7 / 23 / 26 of 35 |
| seeded 0–49 | 1361 (2259) / 1340 (1661) / 1418 (1728) | 151 / 179 / 10 | 38 / 74 / 33 | 1056, 458 / 437, 412 / 427, 408 | 18 / 1 / 70 | 337 / 942 / 954 of 1415 |
| bench 300 | 364 (946) / 1026 (1074) / 1036 (1084) | 189 / 451 / 134 | 17 / 37 / 26 | 10, 25 / 8, 44 / 8, 44 | 0 / 2 / 9 | 43 / 45 / 45 of 53 |

None run through a node, no loops, no wire over a lane's name, on every plan at every commit.
Plan C crosses more than first-fit (30 against 21), as the aggregate allows; 8a703a4's 17 was
first-fit kept by the guard.

**Bench** (R8, p50 raw): graph load 21.8 ms, drag 22.8, the layout alone 7.8 (list load 43.5
beside them). On this host 8a703a4's layout is 31.1 ms with the guard and 6.1 for trackfall
alone; this commit's 8.3 is trackfall plus the vertical spread (about 1.5 ms) and the rule spans
and hooks. Timing is the maintainer's call.

**Screens:** `.local/graph-view/shots/r3/`: plan A, plan C and the dense plan at 1440 and 1024,
light and dark, each canvas whole, and each scrolled 500 px at 1024.

**Gate:** ruff check and format clean; pytest exit 0 (1 skipped); full smoke alone under the
lock in Chromium, 26 of 26 (step 26 with 15 checks); step 26 alone in WebKit, passed.

## Cycle 7: blind, at f186c60 (2026-12-03)

A fresh reviewer worked from the GOAL, the rubric, the mutation guide and the diff against
b94c5fc, with the earlier harnesses. Gate: ruff; pytest exit 0 (1 skipped); the Chromium smoke
alone under the lock, 26 of 26; step 26 alone in WebKit. It measured R11 over 1,050+ random plans
of three shapes, plan A, plan C, dense and the bench; drove the opening scroll and the pinned names
in both engines at 1440 and 1024, pane open and closed; checked the test sweep against an
independent pairwise count on 1,310 drawings (all agree); and ran mutants on the changed code.
Evidence is in `.local/review4/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED | `timeline.py` `_spread` keying | A Z or hook with two runs down keys its last run to the blocker, so arrows into one task fan into a comb 3 px apart (21 of the seeded 50; none on plans A, C or dense). The harness test checks the channel, not the column; P2 and P7 survive. |
| F2 | MEDIUM, CONFIRMED | `hook` fallback; rule gaps | Nine runs come within 6 px of a drawn rule (3 of 250 plans): the hook's fallback when the row has no room, and runs leaving a glyph on the rule's day past the gap. The test covers seeds 0–49 only. |
| F3 | MEDIUM, CONFIRMED | `.graph` padding below 1100 px | At 1024 with the pane open, today opens under the pane: the pane is a sheet there and the canvas has no room to scroll it clear. |
| F4 | MEDIUM, coverage | step 26; wiring tests | Survivors on reachable input: J1 (the pane ignored by `graphSeen`), J5 (today's room), S2 (a rule's last span dropped: the rule no longer runs down every lane), S5 (the rule-clearance oracle reads `RULE_CLEAR` from the code; the lane-name test likewise). |

Observed: 23 of 1,818 single-lane date moves changed another lane's rows, every one through a
rescaled axis, none through a link. R1–R11 otherwise hold; bench graph load 21.4 ms p50 (list
42.9), layout alone 7.9 ms. Measured and accepted for this round: plan C 30 crossings against
first-fit's 21; 13 of the seeded 50 individually worse than first-fit; long right-side detours of
cross-lane links.

## Foreman ruling (2026-12-03)

Changes requested; a short remediation, R4, then a foreman check with the reviewer's probes.

- **F1:** a run down into a task is keyed to that task's harness, whatever its count. The harness
  test checks the column too; P2 and P7 killed.
- **F2:** the hook's fallback never lands within 6 px of a rule (try the other side, else route
  the run as a detour); a rule's gap covers the whole run of a glyph on its day. The test runs
  over seeds 0–249.
- **F3:** not a defect. Below 1100 px the pane is a sheet over the page, so nothing behind it is
  in view; closing it shows today. The opening scroll is checked with the pane closed there.
- **F4:** step 26's near-edge plan puts today where the pane branch decides (about 1050–1150 px
  at 1440); J5 is pinned; a test that a rule runs down every lane; the 6 px clearance and the
  lane-name clearance are written from the contract, not read from the module.
- **Locality:** R11's sentence covers rows moved by links. A date move that rescales the axis
  re-places every lane, as any reload at the new scale would; that stands.
- **Cross-lane routing:** the long right-side detours, plan C, and individual plans worse than
  first-fit go to the seed `issues/graph-cross-lane-routing.md` with its `ROADMAP.md` entry.

## Cycle 8: builder, at 0858233 (2026-12-03)

Remediation R4, per the ruling. No golden changed. The seed goes with the code commit, as
`graph-far-dates` did.

| ID | What changed | Evidence |
|---|---|---|
| F1 | An arrow's last run down, into its task, is keyed to the task's harness whatever its run count; a single run that both leaves the blocker and enters the task stays the blocker's, as before. | `test_arrows_into_one_task_meet_in_one_harness` checks the channel and the column, one (y, x) per task and side, over plan A, dense, the bench and the seeded set. `test_arrows_out_of_one_task_down_one_column_leave_in_one_harness` pins the blocker's side. Hooked combs: seeded 0–249 87 → 0, wide 92 → 0, review 4's any-input 600 plans 210 → 28 (late and same-day entries), bench 1 → 0. P2, P7 killed. |
| F2 | `hook`: off a rule, left of it if the row leaves room (no 18 px cap now), else right of it if 4 px remain to turn into the glyph. A rule's gaps are computed after routing too, covering the whole of each run down out of a glyph on its day. | Runs within 6 px of a drawn rule over review 4's sets (repo 0–249, wide 0–199, any 0–599, plans A and C, dense, bench): 6 → 0. The rule test runs over seeds 0–249 with 6 px written as a literal (0.4 s). Fixtures pin each side of the hook (`gated`). Mutants: left side, right side, the glyph-run gap all killed. |
| F2, deviation | Where neither side keeps 6 px (the task before it in its row ends within the rule's reach), no column can enter the glyph from the left, so no detour exists: the rule breaks across that task's row for the run (`yielded`) instead. Reached by no random plan (0 of 1,650); a constructed fixture reaches it at 14–17 px a day. | `test_a_hook_with_no_room_either_side_of_a_rule_breaks_the_rule_there`; the yield off: killed. For the foreman to confirm. |
| F3 | No code change. Step 26's opening-scroll check at 1024 now asserts the pane is closed first. | Step 26. |
| F4 | Step 26 gains "Near the Pane" (first task 24 days back, last in 5): today (about 1,085 px at 1440) is in view with the pane closed, so it opens at 0, and under the pane when open, so the pane's branch decides. Opening again with today 8 px short of the seen width stays at 0, 7 px short scrolls. `test_a_rule_runs_down_every_lane`: each lane shows some of every rule unless a run out of a glyph on its day takes its place. The 6 px rule clearance and the lane name's extent (32 px start, its ground 8 px past it) are literals in the tests. | J1, J5, S2, S5 killed (`.local/graph-view/r4/mutants4.log`). |
| Seed | `issues/graph-cross-lane-routing.md` (unshaped) and its `ROADMAP.md` Part IV entry: the long right-side detours, plan C over first-fit (30 against 21), 13 of the seeded 50 individually worse, and the spike's edge-row idea. | |

Mutants from review 4's list, rerun with its runner: P2, P7, J1, J5, S2, S5 killed; also S1, S3,
S4, S7, D1, P1, P4, P5, P6, P8, W1, W2 killed. Survivors: S6 (the rule check in
`clear_through`). It only ever tests a blocker's own glyph column, and a rule within 6 px of a
glyph is that day's rule, which now breaks along the glyph's run, so the contract holds either
way (the check keeps more of the rule drawn). P3 survived review 4 as well. Review 4's H1–H3
targeted the old `hook` and no longer apply; the new hook's mutants are above.

Measured (review 3's `metrics3.measure` and the sweep): plan A 23 crossings (first-fit 44),
plan C 30 (21), dense 27 (27), bench 1038 (1071), seeded 0–49 1421 (1734); stranger pairs
sharing a run, down: plan A, plan C, dense 0, seeded 10, bench 117 (132 before). No run through
a node, no loop, no wire over a lane name.

**Bench** (one run, p50 raw): graph load 21.8 ms, drag 23.0, the layout alone 7.9 (list load
44.7 beside them), as at R3.

**Suite time:** the three graph test files take 12.2–12.6 s at f186c60 and at this commit alike;
the 250-seed rule test takes 0.4 s. Full pytest 257 s wall.

**Gate:** ruff check and format clean; pytest exit 0 (1 skipped); full smoke alone under the
lock in Chromium, 26 of 26 (step 26 with 15 checks); step 26 alone in WebKit, passed.

## Cycle 9: foreman, at 9203057 (2026-12-03)

R4 follows the ruling; the foreman re-ran review 4's own probes (`probe_harness.py`,
`probe_wiring4.py`) on the remediated tree.

- **F1:** combs into a task: 0 on plans A and C, dense, the bench, seeds 0–249 and the wide set
  (were 21, 66 and 92); 28 remain on the any-input set, all late or same-day entries. P2 and P7
  killed.
- **F2:** runs within 6 px of a drawn rule: 0 everywhere (were 9). Where a hook has no room on
  either side, the rule yields across that row rather than the wire detouring (no detour exists
  there); reached by a constructed fixture only, 0 of 1,650 random plans, pinned and its mutant
  killed. Accepted. The probe's "rule broken where no node is" now counts the gaps the ruling asked
  for (a gap covers a glyph's whole run on its day) and is no longer a defect measure;
  `test_a_rule_runs_down_every_lane` holds the rule's reach.
- **F3:** step 26 checks the 1024 px opening with the pane closed.
- **F4:** J1, J5, S2 and S5 killed; the clearances are literals from the contract.
- **Locality:** the probe's remaining moves are all date moves that rescale the axis, as ruled.
- **Seed:** `issues/graph-cross-lane-routing.md` with its `ROADMAP.md` entry.
- **Gate:** ruff; pytest exit 0 (1 skipped); the Chromium smoke alone under the lock, 26 of 26;
  step 26 in WebKit. Bench: graph load 21.8 ms p50 against the list's 44.7; layout alone 7.9 ms.

## Foreman ruling (2026-12-03)

Approved.
