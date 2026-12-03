# Review: list-column-widths

## Cycle 1: blind, at a43ca7f (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against dc6c67d, with `spec/` excluded.

It ran the gate (pytest 5,117) and the full smoke (22 steps, green). It drove the real program in
Playwright at 1440, 1024 with touch, 800 and 375 px, with:
- two editors;
- a viewer;
- a second browser for the same person.

It planted 37 mutants: 27 of 27 in Python and templates were killed, and 8 of 10 in JS and CSS.
Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED | `cairn.css` coarse-pointer block, `.list__col-btn` (z-index 3, 44 px ring) | On a tablet, an editor's tap or drag on a number column's handle line hits the column menu's chevron. The menu opens, and the column doesn't resize. A viewer's drag, and drags on text and select columns, work. |
| F2 | DESIGN | `cairn.css` list grid, the trailing `auto` track; `tests/browser/sorting.py` `tracks.pop()` | The filler track has no visible effect. Every box is identical without it, because rows are blocks and fill the view. Step 22's `fills` check can't see it (mutant `no-filler-track` survived). |
| O1 | LOW, observation | `cairn.js`, the release of a held width on `afterRequest` | Untested. It matters only when a save fails or is refused (mutant `no-retire-on-answer` survived). |

**Requirements.** R1–R11 met, R1 with F1's touch caveat. The earlier cycles' contracts hold:
smoke steps 14–19, and lanes and subtasks aligned under a set task width at three widths.

**Scope.** None.

## Foreman ruling (2026-12-03)

Changes requested.

- **F1:** this is the third touch-zone finding in this cycle, after step 14's sort taps at build
  and the 25 px editor note. Fix it by construction. Each edge's 18 px handle zone belongs to
  the handle alone: no other control's box or ring enters it. The name (sort) button and the menu
  chevron share the middle zone. The reviewer's touch drag on an editor's number column, and a
  chevron tap, go into step 22 for every column kind at the minimum width.
- **F2:** accepted as simpler. Remove the filler track, the test helper's special case and the
  extra gap. Q4(d)'s outcome holds without them: a set width is exact, and rows fill the view.
  Step 22's `fills` check is to measure that.
- **O1:** pin it. A save answered 400, or aborted, releases the held width.
