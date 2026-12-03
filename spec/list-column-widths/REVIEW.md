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

## Cycle 2: blind, at 690a79c (2026-12-03)

A fresh reviewer checked the fix commit (0700897..690a79c) against cycle 1's findings and the
ruling, reusing cycle 1's harnesses. Gate green (pytest 5,137); the smoke alone under the lock,
22 of 22. It probed every column kind on touch at 1024 px for an editor and a viewer, at starting
widths and at 80 px; swapped `cairn.js` by route to test the new catch against 400, 403, 500 and
a dropped request; compared mouse layout with the previous tree; and planted 18 mutants: 12
killed, 2 equivalent, 4 graded as coverage. Evidence is in `.local/review2/`.

- **F1, F2, O1:** carried out, each by executed evidence. Cycle 1's failing touch case now hits
  the handle and drags 92 → 140.
- **The catch** hides nothing a person would see: toasts are the same with and without it; the
  only difference is an uncaught rejection on a dropped request. The test's excusal covers only
  htmx's `afterRequest` line and only while offline.

| ID | Grade | Where | Finding |
|---|---|---|---|
| N1 | MEDIUM, CONFIRMED | `cairn.css` coarse-pointer block, the head's middle zone | On touch, an editor's chevron is 24 px wide at every column width, and the name gets the rest: at starting widths a number column's sort is 30 px and a select, date or person column's 42 px (main: 44 or more, by overlapping the edges). Under 126 px the ruling's geometry forces a target under 44; at 126 px and up the 24 px chevron is a choice. No check pins how the middle is split. |
| O-a | observation | `cairn.js` the catch's comment | "a lost answer is told by its toast" is wrong for a 500 or a dropped request: neither shows a toast, here or on main. |
| coverage | LOW | step 22 | The gap count in the list's minimum width is unpinned; off by one is cosmetic. |

## Foreman ruling (2026-12-03, cycle 2)

Changes requested, small.

- **N1:** the fourth touch-target finding. The geometry is settled by cycle 1's ruling (the edges
  belong to the handle), so what remains is one rule for the middle zone, written once: **the
  name comes first.** Sorting is everyone's action; the column menu is an editor's second one.
  The name's target is 44 px wide whenever the middle zone allows; the chevron's ring is 44 px
  when there is room for both, and otherwise gives way first, down to its 24 px button; only then
  does the name give way (18 px at the 80 px minimum, as accepted). Step 22's touch check pins
  the split for an editor at three widths: 80 px, a starting width under 126 px, and one at or
  over 126 px.
- **O-a:** correct the comment to say what the catch does (it stops a dropped request's promise
  rejecting unhandled), with no claim about toasts.
- **Gap count:** declined; cosmetic, and `fills` already holds the outcome.
- **Seed, for the maintainer's Friday check:** whether a touch head should have one target per
  column (tap the name for a small menu: sort, and an editor's field actions) instead of two
  side by side. That removes the trade-off rather than ruling it, but it changes how a tablet
  sorts, so it is his call, not this cycle's.

## Cycle 3: foreman, at 09e6297 (2026-12-03)

The fix merged `main` at bf6a7e8 (38652e7; import conflicts in `views.py` and `fields.py`, both
imports kept), then changed one CSS rule and one comment (09e6297).

- **N1:** the coarse-pointer block now says the rule once, in its comment and in two flex lines:
  the name `flex: 1 1 44px`, the chevron `flex: 0 1000 44px; min-width: 24px`. The chevron
  gives way first, then the name. Step 22 measures the split for an editor at 80 px (18 / 24),
  at a number column's starting 92 px (30 / 24) and at 152 px (70 / 44), and taps the name at
  80 px (it sorts). Cycle 2's two survivors and a chevron-first mutant each turn it red at 92 px.
- **O-a:** the comment says what the catch does.
- **Seed:** `issues/touch-head-one-target.md` and its ROADMAP entry, for the maintainer.
- **Gate:** EXIT 0 in 598 s: the spec-id check, the port grep, ruff, step 22, pytest (1,132
  passed, 1 skipped), and the smoke alone under the lock, 22 of 22.

Production code under `src/`: +370 net against `main`, under the cap of about +430.

**Verdict: approved.**
