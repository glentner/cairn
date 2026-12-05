---
status: adopted:subtasks-open-like-a-drawer
kind: fix
appetite: small
lane: public
---

# Subtasks open like a drawer: no view transition on a swap in place

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Opening a task's subtasks in the list stutters instead of sliding open. The maintainer saw it on
a project of about 20 tasks, one with 5 subtasks, and the app as a whole feels less snappy than
it was.

A measured investigation (2026-12-04) found two causes, neither in the server (2–4 ms) nor in the
list's redraw-and-morph design (the chevron's swap is a plain `outerHTML` of the task's branch, as
it was before the morph):

1. **The global view transition** (`globalViewTransitions` in `base.html`). Every swap snapshots
   the page, drops about 3 frames, and cross-fades the whole page for about 250 ms, so the rows
   below the parent show in their old and new places and then snap. Click to fully shown: about
   315 ms with transitions, 9 ms without (20 tasks; 377 against 39 ms at 4× CPU; WebKit alike).
   Opening the pane shows the same picture (about 300 ms against 33 ms).
2. **A cut-off fade.** The swapped branch includes the parent row, which takes `.htmx-added`'s
   200 ms fade (`cairn.css`); htmx removes the class at settle (20 ms), so the row flashes
   near-transparent and pops back.

List size barely matters (20 against 100 tasks), and no long task appears.

## Outcome / vision

A swap in place (a branch opening or closing, the pane opening, a row redrawn) shows its result
in the next frame or two, and a branch opening or closing moves like a drawer.

## Sketch of the acceptance criteria

- **R1** — A swap that changes part of the page in place SHALL NOT run a view transition; a
  navigation to another page MAY keep one.
- **R2** — A row that is re-sent unchanged SHALL NOT fade or flash.
- **R3** — Opening or closing a task's subtasks SHALL animate their height like a drawer, and the
  rows below SHALL move with it, not jump.

## Notes

- R1 also removes most of `issues/input-lost-during-transition.md` (input lost while a transition
  runs); shape the two together or let this one land first and re-measure that one.
- For R3, one option: send the subtask rows with the list but hidden (or keep them after the
  first open), toggle them on the client with a `grid-template-rows` 0fr→1fr transition, and let
  the request that remembers the open state go in the background, which also takes the network
  round trip out of the click.
- Not yet measured: whether an edit's redraw-and-morph is itself slower than a plain swap. If it
  is, that belongs to `issues/redraw-efficiency.md`.
