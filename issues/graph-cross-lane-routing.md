---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Cross-lane links on the graph detour and cross more than they need to

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The graph places each lane's rows from that lane's own links ("trackfall", `timeline._trackfall`),
so a change in one lane never reshuffles another. Links between lanes get no say in where their
ends sit, and the router (`timeline._Router.route`) has to reach them through whatever rows lie
between. Three effects were measured and accepted in `graph-view`'s review 4 (2026-12-03):

- **Long right-side detours.** When the rows between close every column from the blocker's
  glyph to the waiting task, no left-to-right path exists. The router then takes the nearest
  clear column, often well right of the task, and comes back left along a channel. On the
  realistic 34-task plan 8 arrows run more than 40 px past their ends and 8 double back. On the
  redraw bench's 300 tasks the counts are 44 and 8, and 26 well-dated arrows still detour left
  through the tray's gutter.
- **One realistic plan crosses more than first-fit.** On a four-lane realistic plan the review
  built ("plan C"), the drawn graph crosses 30 times. First-fit rows under the same routing
  cross 21 times.
- **Individual plans worse than first-fit.** The bound holds in aggregate: over the 50 seeded
  random plans in `tests/test_timeline_wiring.py`, 1421 crossings against first-fit's 1734. But
  13 of those 50 plans each cross more than first-fit.

None of these breaks the graph's contract: no arrow runs through a node, every well-dated arrow
enters its task's glyph from the left, and the aggregate bound holds. They do make the wiring
harder to follow where work hands off from one lane to the next, which is where people look.

## Why it was deferred

Out of `graph-view`'s scope (the foreman's ruling on review 4, 2026-12-03). The cycle's global
guard, which drew first-fit rows wherever they crossed less, was removed in remediation R3. It
broke the per-lane shape and lane locality on about a quarter of random plans. A fix here means
letting cross-lane links influence rows without giving that up, and that is a design question,
not a routing patch. The behaviour comes from `graph-view` itself; it is not pre-existing.

## Outcome / vision

Work handed from one lane to the next reads as cleanly as a chain within a lane: cross-lane
arrows run short and left to right where the dates allow, and no realistic plan crosses more
than first-fit rows would.

## Sketch of the acceptance criteria

- **R1**: WHEN a cross-lane link is well dated and a left-to-right path between its ends exists
  through some choice of rows in the two lanes, the graph SHALL draw it without running past
  either end.
- **R2**: The graph SHALL cross no more arrows than first-fit rows under the same routing on each
  realistic plan in the wiring test, and not only in aggregate.
- **R3**: A change in one lane SHALL still move no other lane's rows except through links that
  touch both lanes.

## Notes

- Idea from the wiring spike (`graph-view`, before remediation R2): prefer edge rows for tasks
  linked to the next lane. Put a task whose link goes to the lane below on its lane's bottom
  rows, and a task waited on from the lane above on its top rows, so the link crosses no rows
  between. This makes cross-lane links an input to row choice, so R3's wording is open for
  shaping.
- Open for shaping: a per-link route search wider than "first shape that fits" (for example,
  stairs that may step through a channel right of the task and back); or a bounded,
  lane-local fallback in place of the removed global guard.
- Related: `spec/graph-view/REVIEW.md` (cycles 5 to 7 and the foreman's rulings),
  [`issues/graph-far-dates.md`](graph-far-dates.md).
- Found by: `graph-view`'s blind reviews 3 and 4, 2026-12-03.
