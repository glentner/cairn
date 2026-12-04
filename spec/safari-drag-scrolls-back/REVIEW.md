# Review: safari-drag-scrolls-back

## Cycle 1: blind, at 4dfa279 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric and the mutation guide;
- the diff against 4649a84, with `spec/` excluded.

It ran the gate (pytest 5,545) and the full smoke alone under the lock: WebKit 26 of 26; Chromium
26 of 26 on a rerun, after a first run timed out in step 26's graph tray drag (the graph page has
no `.list`, so this change's drag rules can't match there; read as load). It drove the real
program in both engines with overlay scrollbars and with scrollbars that take room, against the
base tree, and planted 7 mutants: 3 killed, 4 survived (graded below). Evidence is in
`.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED | `cairn.css:925-926`, the two `.view::after` rules | A long list at its bottom, a row held near the bottom edge: the drag autoscrolls into the 24 px of room the `::after` adds, and about 0.2 s after the drop the room goes and the list snaps back: 24 px with overlay scrollbars (macOS's default), 9 px with bars that take room. Base, and the one-line rule alone, snap 0. Breaks the Clarification's no-jump line in the default case. |
| D1 | DESIGN | the same rules, and their 0.2 s `transition` delay | `.view:has(.list .is-ghost) { overflow-x: hidden; }` alone meets R1–R6 in both engines and both scrollbar modes (mutant M5, both `::after` rules removed, passes steps 18 and 24). The two extra rules help only where bars take room, depend on 200 ms outlasting WebKit's scrollbar re-layout, and cause F1 where bars don't. The one-line version's own cost: with bars that take room, a jump of up to the bar's height at drag start when scrolled within that height of the bottom; none with overlay bars. |
| O1 | LOW, coverage | step 18 | Mutant M3 (keyed on the press class, `.is-chosen`) survives: the Clarification's "a press without a drag leaves the scrollbar alone" has no committed check. The probe shows the built code keeps it. |

M4 (any ghost, board included) likely equivalent: the board scrolls in `#board`, not `.view`.

**Requirements.** R1–R6 met in both engines and both scrollbar modes. **Scope.** None.

## Foreman ruling (2026-12-03)

Changes requested.

- **D1, F1:** take the simpler construction. Keep the one rule,
  `.view:has(.list .is-ghost) { overflow-x: hidden; }`, and remove both `::after` rules and their
  timing. That removes F1. Amend the no-jump Clarification as a dated note: with overlay
  scrollbars nothing moves; where scrollbars take room, a list scrolled to within the bar's height
  of its bottom may move by up to that height when a drag starts. That is the same accepted cost
  as the bar itself disappearing for the drag, and it isn't worth a timer or a measurement in JS.
  The gate's `no-jump` check follows the amended line.
- **O1:** pin it. Step 18 checks that a grip pressed without moving leaves the view's
  `overflow-x` as it was.
- **Step 26's timeout:** not this cycle's; noted. If it recurs, it joins the smoke-flake seed.

## Cycle 2: blind fix check, at a00b14b (2026-12-04)

A fresh reviewer checked the fix (c74504c..7287c60) and the merge of main (03096f5) against cycle
1's findings and the ruling, in both engines and both scrollbar modes. Gate green (pytest
5,547); the smoke alone under the lock: Chromium 26 of 26; WebKit failed once at step 24 (N1),
then 26 of 26. Evidence is in `.local/review2/`.

- **D1, F1:** carried out. One rule is left; the jump-end probe snaps back 0 px in both engines
  and both modes, and putting cycle 1's `::after` rules back brings the 24 px and 9 px snaps
  back (positive control). The amended no-jump line holds: overlay, nothing moves; bars that take
  room, a list at its bottom moves by the bar's 15 px as a drag starts.
- **O1:** carried out. `press-holds` kills M3 and M8 in both engines.
- **The merge** touched nothing the drag rule or its checks rely on.

| ID | Grade | Where | Finding |
|---|---|---|---|
| N1 | MEDIUM, CONFIRMED | `tests/browser/board.py`, `drag-sideways` | The cycle's own board check turns round within one lift; in WebKit SortableJS's autoscroll often doesn't (the cycle's `drag_down` already works around it with two lifts). Under load the first full WebKit smoke failed `(333, 333, 243)`: back 90 px against a 100 px bound. Alone it passed 6 of 6. |
| N2 | LOW, coverage | the no-jump line | Nothing under `tests/` checks it: mutant M9 (cycle 1's `::after` rules back) survives steps 18 and 24. |
| O | OBSERVATION | Playwright WebKit, base and built alike | A row that swaps place mid-view scrolls the list up 100–120 px; Chromium never moves. Predates this cycle. |

## Foreman ruling (2026-12-04)

Changes requested, for N1 only.

- **N1:** the board check lifts twice, once per direction, as `drag_down` does. A check that can
  fail under load is the class the smoke-flake seed is about; this cycle doesn't add one.
- **N2:** accepted as is. The no-jump line is checked by the cycle's gate
  (`verify/drag_scroll.py`, whose `no-jump` kills the `phantom-room` mutant); it isn't a smoke
  check because only an injected scrollbar style shows the room-taking case.
- **O:** not this cycle's. It goes on the maintainer's Safari check list: does a row swapped
  mid-list scroll the list in real Safari?
- The fix is to a test only: the foreman checks it (cycle 3), by step 24 run repeatedly in WebKit
  under load.

## Cycle 3: the foreman's check, at 193d1c3 (2026-12-04)

The fix (dd0dab1..193d1c3) changes `tests/browser/board.py` and the spec only. Step 24's
`drag-sideways` now lifts twice, once per direction, asserts each lift started a drag, that the
board was still scrolled before the second lift, and that every column ends with its own cards.
Step 24 alone passed 10 of 10 in WebKit and once in Chromium, each run scrolling 333 px out and
all the way back; a board hidden sideways during a drag fails it in both engines,
`(333, 0, 0, 0)`. The full gate is green: pytest 5,547, the smoke 26 of 26 in both engines.

## Foreman ruling (2026-12-04)

Approved.
