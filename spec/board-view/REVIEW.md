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
