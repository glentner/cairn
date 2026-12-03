# 02 — The grid: set widths, the slack, the floor

Scope: how set widths reach the project list's grid at 720 px and up, where the slack goes
(Q4(d)), how the narrowed-view rule yields (Q7), subtask rows under a set width, and what stays
at phone width (R6). Read: `src/cairn/web/static/css/cairn.css` (`.list`, `.list__task`,
`.list__head`, `.task-row`, the chevrons' `:has(.task-row__chev)` rules, `.task-kids`'
`--indent`, `@container view (max-width: 640px)`, the phone block),
`templates/projects/list.html`, `tests/test_list_widths.py`. Revised after the adversarial
review (F1, F4, F9).

## Today

Five `--cols` grids: `.list` (also My Tasks' at wide), the chevrons' variant, the 640 px
container's two, and My Tasks' narrow one. The project list's four differ only in the lead
track (`--lead-w` with chevrons) and Assignee/Due (156/112, or 104/84 in a narrowed view). The
title is `minmax(0, 1fr)`; `.list:not(.list--mine)` has `min-width: calc(580px + --fields-w)`
(plus the lead and a gap), so a list with many fields overflows and the title sits at a 200 px
floor (280 px in a narrowed view, where Assignee and Due shrink and the 580 stays).
`--field-cols` and `--fields-w` (sum + 8 px a field) are drawn by the template.

Every line (`.list__head`, each `.task-row`) is a grid of its own on `--cols`. A subtask row
pads its left by `--indent` (28 px a level, capped at 112 px, set on `.task-kids`), and today
the title's `1fr` absorbs it, so every column right of the title stays under its name.

## Probe A/B (Chromium headless shell, static page; lab under `$TMPDIR`)

`--cols: 16px 28px var(--title, minmax(0, 1fr)) [task-end] var(--w-a, 156px) var(--w-d, 112px)
var(--field-cols,) 28px auto` with `--title: calc(var(--w-task) - 60px)`:

| case | resolved tracks |
|---|---|
| no `--w-task` | `16 28 184 [task-end] 156 112 140 28 0` — `--title` is invalid at computed-value time, its fallback `minmax(0, 1fr)` applies, the empty `auto` track is 0 |
| `--w-task: 150px` | `16 28 90 [task-end] 156 112 140 28 94` — the title is exact, the `auto` track takes the slack |
| `--w-task: 300px; --w-a: 90px`, overflowing | `16 28 240 [task-end] 90 112 …` — each var applies, the rest keep their default |

So "unset" needs no branch: a custom property built from an unset one is invalid and falls
back, and an empty `auto` track stretches only when no `fr` track exists. That is Q4(d) by
construction.

## Probe F1: subtask rows under a set width (re-run after the review)

The review found that with an exact title a subtask row's `--indent` is no longer absorbed: its
cells shift right by the indent. Its page (a head, a row, a depth-2 subtask, chevrons, two
fields) declared `--title`/`--cols` on `.list`; the re-probe adds a depth-4 (capped) subtask and
declares them **on the lines** instead, with the line's indent subtracted:
`--title: calc(var(--w-title) - var(--task-chrome) - var(--indent, 0px))`.

| page | case | Assignee lefts (head, row, subtasks) | task-end lines | title tracks |
|---|---|---|---|---|
| on `.list` (review's page) | `--w-title: 300px` | 340, 396 | 332, 388 | 212, 212 |
| on the lines | unset | 328 | 320 | 200, 144, 88 |
| on the lines | `--w-title: 300px` | 340 | 332 | 212, 156, 100 |
| on the lines | `--w-title: 288px` (min) | 328 | 320 | 200, 144, 88 |
| on the lines | 288 px, scrolled to the end | 32 | 292 | 200, 144, 88 |

One left and one `task-end` per case: every line lines up, at any depth, set or unset, scrolled
or not. At the 288 px minimum the deepest subtask keeps an 88 px title. A custom property
computes where it is declared, so a `--title` declared on `.list` can't see a line's `--indent`;
declared on the line, it can.

## Design that follows

- One project grid, declared on the project list's lines
  (`.list:not(.list--mine) :is(.list__head, .task-row)`):
  `--title: calc(var(--w-title) - var(--task-chrome) - var(--indent, 0px))` and
  `--cols: 16px var(--lead-track,) 28px var(--title, minmax(0, 1fr)) [task-end]
  var(--w-assignee, var(--assignee-w)) var(--w-due, var(--due-w)) var(--field-cols,) 28px auto`.
  The variables they read (`--w-*`, `--task-chrome`, `--lead-track`, `--assignee-w`,
  `--due-w`, `--field-cols`) are set on `.list` and inherited. Three of the four project copies
  go; My Tasks keeps `.list`'s grid and its own narrow one, unchanged (non-goal).
- `--task-chrome` = grip + checkbox + two gaps (16 + 28 + 16 = 60 px), or with the chevrons'
  lead and a third gap (16 + 20 + 28 + 24 = 88 px); the chevrons' rule sets it and
  `--lead-track: var(--lead-w)`.
- `--task-w: var(--w-title, calc(var(--task-chrome) + var(--title-floor)))` on `.list`, and the
  list's `min-width` = `--task-w` + Assignee + Due + `--fields-w` + 28 px + four gaps. Figures:
  without chevrons 260 + 156 + 112 + 28 + 32 = 588 px plus fields (today 580); with chevrons
  288 + 156 + 112 + 28 + 32 = 616 (today 608); narrowed 340 + 104 + 84 + 28 + 32 = 588 (today
  580). Each is today's floor plus the filler's 8 px gap; the title floor stays 200 px (280 px
  narrowed). `--task-w` is the list's floor only; R9 no longer reads it (brief 04).
- Field widths: the template draws `--w-field-<id>: <px>` for each column (set or starting),
  `--field-cols: var(--w-field-3) var(--w-field-7) …` and `--fields-w: calc(var(…) + … + 8px·n)`,
  so a width the page changes moves its track and the floor together (brief 03).
- `--w-title`, `--w-assignee`, `--w-due` are drawn only when set.

## The narrowed view (Q7, F4)

The 640 px container rule is re-expressed only as far as set widths need: it stops declaring
grids and sets `--assignee-w: 104px; --due-w: 84px; --title-floor: 280px` on the list. A set
Assignee or Due width overrides the first two through the grid's `var(--w-…, …)`; an unset one
keeps 104/84; the floor stays today's. Its other declarations (the team pill, the header wrap)
are untouched.

The container query matches only where the view's content box is 640 px or less, and in
today's layout nothing makes it so at 720 px and up: the view pads 32 px a side, so it is at
least 720 − 64 = 656 px; from 1100 px the sidebar leaves at least 1100 − 248 − 64 = 788 px; and
the pane lies *over* the list at every wide width (`position: absolute` from 720 px, B21), so it
never narrows the view. GOAL Q7's premise ("an open pane narrows the view") doesn't hold on
`main`; its ruling still stands, as a rule for whenever the view is that narrow. The browser
check forces the case and says so: a test-only style caps `.view`'s width at 680 px (content
616 px) at a 1280 px viewport; it asserts an unset Due column measures 84 px (precondition: the
rule is live), then sets Assignee to 200 px and asserts 200, and that Due, unset, stays 84.

## Where the filler goes

Q4(d): "an empty track after the last column". Placed after the trailing 28 px track, every
row's cells auto-place as today and the filler stays empty with no rule. The cost: with a set
task width, "+" and the Details chevron sit just after the last column rather than at the view's
right edge. Accepted by the foreman (Q-A).

## Phone (R6)

The phone block gives `.task-row` its own `grid-template-columns` and hides `.list__head`; none
of the new variables is read there, and every new rule is inside `@media (min-width: 720px)` or
the 720 px-and-up container. The `style` on `.list` carries the variables at every width,
harmlessly.

## Tests that change

`tests/test_list_widths.py` asserts `[task-end]` in every `--cols` grid: it holds for three.
Step 18's `pinned`, `heads-in-view` and floor checks keep running on unset widths and stay the
regression net for the restructure.
