# 02 — The grid: set widths, the slack, the floor

Scope: how set widths reach the project list's grid at 720 px and up, where the slack goes
(Q4(d)), how the narrowed-view rule yields (Q7), and what stays at phone width (R6). Read:
`src/cairn/web/static/css/cairn.css` (`.list`, `.list__task`, `.list__head`, `.task-row`, the
chevrons' `:has(.task-row__chev)` rules, `@container view (max-width: 640px)`, the phone block),
`templates/projects/list.html`, `tests/test_list_widths.py`.

## Today

Five `--cols` grids: `.list` (also My Tasks' at wide), the chevrons' variant, the 640 px
container's two, and My Tasks' narrow one. The project list's four differ only in the lead
track (`--lead-w` with chevrons) and Assignee/Due (156/112, or 104/84 in a narrowed view). The
title is `minmax(0, 1fr)`; `.list:not(.list--mine)` has `min-width: calc(580px + --fields-w)`
(plus the lead), so a list with many fields overflows and the title sits at a 200 px floor
(280 px in a narrowed view, where Assignee and Due shrink and the 580 stays).
`--field-cols` and `--fields-w` (sum + 8 px a field) are drawn by the template.

## Probe A/B (Chromium headless shell, static page; lab under `$TMPDIR`, deleted)

`--cols: 16px 28px var(--title, minmax(0, 1fr)) [task-end] var(--w-a, 156px) var(--w-d, 112px)
var(--field-cols,) 28px auto` with `--title: calc(var(--w-task) - 60px)` declared on the list:

| case | resolved tracks |
|---|---|
| no `--w-task` | `16 28 184 [task-end] 156 112 140 28 0` — `--title` is invalid at computed-value time, its fallback `minmax(0, 1fr)` applies, the empty `auto` track is 0 |
| `--w-task: 150px` | `16 28 90 [task-end] 156 112 140 28 94` — the title is exact, the `auto` track takes the slack |
| `--w-task: 300px; --w-a: 90px`, overflowing | `16 28 240 [task-end] 90 112 …` — each var applies, the rest keep their default |

So "unset" needs no branch: a custom property built from an unset one is invalid and falls
back, and an empty `auto` track stretches only when no `fr` track exists. That is Q4(d) by
construction: while the task column has no set width its `1fr` takes the slack and the filler
is 0; once it is set the filler takes it.

## Design that follows

- One project `--cols`, on `.list:not(.list--mine)`:
  `16px var(--lead-track,) 28px var(--title, minmax(0, 1fr)) [task-end]
  var(--w-assignee, var(--assignee-w)) var(--w-due, var(--due-w)) var(--field-cols,) 28px auto`.
  The chevrons' rule sets `--lead-track: var(--lead-w)` and `--task-chrome`; the 640 px rule
  sets `--assignee-w: 104px; --due-w: 84px; --title-floor: 280px`. Three of the four project
  copies go. My Tasks keeps `.list`'s grid and its own narrow one, unchanged (non-goal).
- `--title: calc(var(--w-title) - var(--task-chrome))`, `--task-chrome` = grip + checkbox +
  two gaps (60 px), or with the lead + a third gap (88 px).
- `--task-w: var(--w-title, calc(var(--task-chrome) + var(--title-floor)))`: the pinned column's
  width whenever the list overflows (R9's input, brief 04).
- `min-width` = `--task-w` + Assignee + Due + `--fields-w` + 28 px + four gaps. It is the same
  floor as today (title 200 px, 280 px narrowed) plus the filler's gap (8 px).
- Field widths: the template draws `--w-field-<id>: <px>` for each column (set or starting),
  `--field-cols: var(--w-field-3) var(--w-field-7) …` and `--fields-w: calc(var(…) + … + 8px·n)`,
  so a width the page changes moves its track and the floor together (brief 03).
- `--w-title`, `--w-assignee`, `--w-due` are drawn only when set. Q7: a set width applies in a
  narrowed view too, where an unset Assignee or Due still takes 104/84 from the container rule.

## Where the filler goes

Q4(d): "an empty track after the last column". Placed after the trailing 28 px track, every
row's cells auto-place as today and the filler stays empty with no rule. Placed before it, the
trailing cell (the "+" in the head, the Details chevron in a row) would need explicit placement
in every line. The first is chosen; the cost is that, with a set task width, "+" and the
Details chevron sit just after the last column rather than at the view's right edge. Flagged for
the gate.

## Phone (R6)

The phone block gives `.task-row` its own `grid-template-columns` and hides `.list__head`; none
of the new vars is read there, and every new rule is inside `@media (min-width: 720px)` or the
720 px-and-up container. The `style` on `.list` carries the vars at every width, harmlessly.

## Tests that change

`tests/test_list_widths.py` asserts `[task-end]` in every `--cols` grid: it holds for three.
Step 18's `pinned`, `heads-in-view` and floor checks keep running on unset widths and stay the
regression net for the restructure.
