# Review: touch-head-one-target

## Cycle 1: blind, at 61564b7 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric and the mutation guide;
- the diff against 4649a84, with `spec/` excluded.

It ran the gate (pytest 5,547) and the full smoke alone under the lock, 26 of 26 in Chromium and
in WebKit. It drove the real program at 1280, 1024 (mouse and touch) and 375 px, in both engines,
for an editor and a viewer, scanning each head cell's centre line with `elementFromPoint`, and
compared the mouse head with the base tree (byte-identical shots and boxes). It planted 17
mutants: 16 killed, 1 survived. Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED | `cairn.css` coarse-pointer block, `.list__head > .list__col > .list__name` | By touch, the Task name column's name doesn't reach across its middle zone: Task name's `.list__col` sits inside `.list__task`, so the stretch rule never applies. In a 200 px cell the name takes 75 px, the next 105 px reach nothing, the handle the last 19. Main is the same. The 44 px floor holds; R1's "whole middle zone" doesn't, and step 22 doesn't measure Task name. |
| F2 | LOW, coverage | step 22 `_ZONES` (±6 px) | Mutant M14 (no `.list__name::before`, the 44 px-tall ring) survived steps 22 and 14. The shipped ring reaches ±21 px; nothing pins it. |

Not findings: `tests/browser/sorting.py`'s docstring (lines 15–17) still says each name posts its
own sort at 1024 px with touch.

**Requirements.** R1 met except F1; R2–R7 met. **Scope.** None.

## Foreman ruling (2026-12-03)

Changes requested.

- **F1:** fix it. R1 is the contract, and the GOAL's Problem claim that Task name already has its
  whole middle zone was wrong. By touch, Task name's name reaches across its middle zone like
  every other column's, by the same one rule (widen the selector, or give the task column's head
  the same structure; whichever reads simpler), and step 22 measures Task name with the four
  other kinds. Correct the GOAL's Problem sentence as a dated note, not a rewrite.
- **F2:** pin it here; it's one check in the step this cycle already owns. Step 22 samples a
  name's target at ±20 px from the centre line too.
- **The docstring:** fix it.
