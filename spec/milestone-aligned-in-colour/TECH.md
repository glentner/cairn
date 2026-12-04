---
slug: milestone-aligned-in-colour
title: A milestone lines up with its column, in its project's colour
kind: fix
appetite: small
status: in_progress
branch: milestone-aligned-in-colour
base: main
current_phase: P1
last_updated: '2026-12-04'
phases:
- id: P1
  name: The diamond takes a circle's room and its project's colour
  status: pending
  satisfies:
  - R1
  - R2
  - R3
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke --steps 21-21 && uv run python -m tests.browser.smoke --steps 21-21 --engine webkit
review:
  last_reviewed_commit: ''
  verdict: ''
  blocked_reason: ''
  cycle: 0
---

# TECH.md — A milestone lines up with its column, in its project's colour

The frontmatter above is the resume ground truth; the phase's checklist below is the work.

## Conventions (apply to every phase)

- Commit conventions, code style and invariants come from the repo's `AGENTS.md`; this change
  walks § 8 (the interface) and § 9 (tests, goldens).
- The smoke in `verify:` runs alone, under the shared smoke lock, after the steps before it pass
  on the same tree. The full smoke runs in CI. Probes use ports 8861–8870.

## Construction

**Alignment (R1).** The diamond stays a square turned by `rotate`, which never moves layout, so
its box is what lines up. A margin of 2.5 px on every side makes the 15 px square a 20 px box
(a row's, a card's tick) and the 13 px one an 18 px box (a subtask line's, the done button's
tick), each exactly the circle's. The board card's 1 px nudge for the circle becomes 3.5 px for
the diamond.

**Colour (R2).** Every place a tick is drawn already sits inside an element carrying its
project's `.c-<colour>` class: a project's list, board and graph (`.project`) and the pane
(`.detail`, the list's project or the task's first home). Only the lists that mix projects
(My Tasks, a person's page, a team's page) don't; there the row gives a milestone's tick the
class of its first home the viewer sees (`row_homes`, the same project its first chip shows),
through `check.html`'s `tint`. A task's tick gets no class, so nothing about a task changes. A
project always has a colour (the column defaults to sky, and `colour` turns an unknown name into
slate, the same default the dot and capstone get); the CSS fallback outside any `.c-` class is
slate's tokens too.

**Contrast (R3).** The diamond's colour is `light-dark(var(--tint-ink), var(--tint-dot))`:

| scheme | outline, and fill when done | check on the fill |
|---|---|---|
| light | `--tint-ink` (light value): 4.9:1 or more on the page, 5.3:1 or more on white | white: 5.3:1 or more |
| dark | `--tint-dot`: 5.0:1 or more on the dark surface | the dark surface colour: 5.0:1 or more |

`--tint-dot` alone fails on white for eleven of the twelve (butter 1.7:1, peach and mint 2.1:1;
only lavender and lilac pass 3:1), so light uses the ink. In dark every dot passes, and the dark
inks are paler than the dots, so a white check on them would not read; dark uses the dot with a
check in the surface colour. The worst pair in each case is butter's ink on the page (4.9:1)
and lavender's dot on the dark surface (5.0:1); WCAG asks 3:1 of a control's outline.

---

## Phase P1 — The diamond takes a circle's room and its project's colour
**Satisfies:** R1–R3 · **Depends on:** —

- [ ] Red first, on the base: step 21 (`tests/browser/milestones.py`) `line-up` (a milestone
  row's and a milestone subtask line's titles start 5 px left of a task's) and `colour` (the
  diamond's outline is grey); `tests/test_milestone_rows.py`'s mixed-list test (no colour
  class on the tick).
- [ ] `cairn.css`: the diamond's margin, the card's nudge, `--milestone` and its check colour,
  the still diamond's outline, the graph's milestone glyph.
- [ ] `check.html` takes `tint`; `task_row.html` passes a milestone's first home's class in a
  mixed list.
- [ ] Tests: step 21's `line-up` and `colour` checks, its seed's milestone subtask and second
  project; the mixed-list template test.
- [ ] Goldens: `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, in a commit of their
  own.
- [ ] For a human: before and after, light and dark, under
  `.local/milestone-aligned-in-colour/shots/`.
- **Verify:** the frontmatter `verify:`.
- **Touches:** `src/cairn/web/static/css/cairn.css`,
  `src/cairn/web/templates/components/check.html`,
  `src/cairn/web/templates/components/task_row.html`, `tests/browser/milestones.py`,
  `tests/test_milestone_rows.py`, `tests/golden/rows/`.
