# Review: board-view

## Cycle 1: blind, at ee2cdfe (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against e6659bc, with `spec/` excluded.

It ran the gate (pytest 5,352, exit 0) and the smoke alone under the lock (24 steps, the board's
included). It probed rights as five people across six groupings, parity with the list over 60
tasks × 6 groupings × 5 sorts × Show completed (from a database oracle), statement counts at 20
and 200 cards, real drags in a browser (within and across columns, sorted and manual, a 403
snap-back), and screens at 375, 820 (touch) and 1440, light and dark. It planted 26 mutants plus
4 script mutants. Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, coverage | `cairn.js` `taskGroup`, the `sortables` destroy list, `sort: !…data-no-reorder`; `tests/browser/board.py` | The script half of R5 and R6 is not pinned: three script mutants pass step 24 (a sorted column reorders by drag; stale Sortables keep `sort` after a sort change; an archived option's column takes a card and throws with no POST). The code is correct today; the reviewer's own browser probe kills all three. |
| F2 | LOW, CONFIRMED | `cairn.js` `dropHeld` with `dropped` | A redraw held through a drag is thrown away when the drop is then refused (403): the card snaps back, but the board stays stale until the next redraw (R7). Needs rights revoked mid-drag; the list shares the code and the defect. |
| M20 | LOW, coverage | `components/task_marks.html` `waits` | Dropping `and not task.completed_at` survives the suite: the hourglass would show on completed rows and cards. Moved, not written, by this diff. |

**Requirements.** R1–R11 met, R5 and R6 with their script half unpinned (F1) and R7 with F2's
edge exception. Rights: view-only members and archived options refused on both routes, no
grip, drop or Sortable on assignee and team boards. R8: the board equals the list and stays flat
from 20 to 200 cards in every grouping. The list's goldens differ only in the switch and the
drop attributes; its row markup from the shared macros is byte-identical; the app's `.card`
panels are unchanged.

**Scope.** None beyond the GOAL.

## Foreman ruling (2026-12-03)

Changes requested; all three in one remediation, R1:

- **F1:** extend step 24 with the three cases the reviewer's probe drives (a within-column drag
  on a sorted board posts nothing; a sort change then a drag, so stale Sortables are caught; a
  drop on an archived option's column takes nothing and posts nothing). Show each of J01s, J03s
  and J04s red against the new checks.
- **F2:** fix it in the shared drop code, for the list and the board at once: a refused drop
  still lands the redraw it held (or, if none, leaves the page as it was), so the page always
  ends where a reload would. Pin it with a test. This is the same defect the graph plan meant to
  fix in that code; it lands here first and the graph merges it.
- **M20:** pin the hourglass's absence on a completed row and card with a test.

## Cycle 2: foreman, at 6ad9e8e (2026-12-03)

R1 follows the ruling. Merged with main at 66b164a first (#43's pill rule; the smoke now runs the
pills step as 23 on 8806 and the board as 24 on 8804).

- **F1:** step 24 gains `sorted-column` (a title sort posted as the menu posts it, then a drag
  within a sorted column: no `/move`, columns unchanged) and `archived-column` (the option
  archived: its column has no drop path, a dragged card is not taken, nothing is posted). The
  reviewer's J01s, J03s and J04s and J02 are each killed by the new checks.
- **F2, by construction:** `dropHeld` is gone; `dropped` takes the redraw held through its drag
  for rows, cards and sections alike. Put back in place, nothing is sent and the held redraw
  lands; a move answered is newer; a move refused or failed puts the item back and then lands the
  held redraw unless a newer one has landed since (`landed`, counted in `put`). Red first on the
  board and on the list ("the redraw held through the refused drop never landed"), green after,
  and a mutant on the fix is killed.
- **M20:** `test_a_completed_task_shows_no_hourglass`, on the row and the card, with completed
  shown.
- **Gate:** ruff; pytest 5,353, 0 failures; the smoke alone under the lock, 24 of 24 (step 24
  with 13 checks).

## Foreman ruling (2026-12-03)

Approved.
