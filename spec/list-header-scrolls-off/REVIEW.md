# Review: list-header-scrolls-off

## Cycle 1: blind, at b799a8b (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against 1ebb682, with `spec/` excluded.

It ran the gate (pytest 5,255, exit 0), the smoke alone under the lock (22 of 22, step 18 with 13
wide-list checks) and the change's own check (19 checks, all as `--expect fixed` says). It
measured the header, notice, lines and empty state at both ends at 1440, 1280, 1024 (mouse and
touch, light and dark), 720, 719 and 375, on base and head, as an editor and a viewer; drove the
header's controls with real clicks, taps and Tab at the right end; and planted 10 CSS mutants: 9
killed, 1 survived. Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | LOW, coverage | `cairn.css`, `.list:not(.list--mine) > .empty` margin | Deleting the margin keeps step 18 green. It holds the empty message's box where `main` centres it on a list that isn't wide; without it the message moves 8 px right. No R-ID covers that case. |

**Requirements.** R1–R7 met. The header travels 28 px, as a section head does; every header
control opens or acts beside itself at the right end without scrolling the view. The 24 px of
extra scroll at the right end appears on wide lists only, as accepted in the GOAL. At 719 px and
below every measured box equals base.

**`.project { display: contents }`.** The element has no role or name; the accessibility tree
and Tab order are identical to base at four widths, its colour class still reaches its
descendants, and no script measures it.

**Scope.** None beyond the GOAL.

## Foreman ruling (2026-12-03)

Approved. F1 is a coverage gap on a case no requirement names, and the rule it guards is one
declaration whose purpose its comment states; it does not earn a cycle. Accepted as is.
