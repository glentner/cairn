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
