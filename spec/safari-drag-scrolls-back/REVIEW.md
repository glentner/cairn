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
