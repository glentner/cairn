# GOAL — Put the due date first in a task's fields, so it sits in the same place on every row

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Keep this at the right altitude: solved and bounded, but not over-specified — leave design
> freedom for the plan. Edit requirements here; do **not** silently drift them during build.

- **slug:** row-meta-order
- **kind:** fix
- **appetite:** small

## Problem

A list row draws a task's fields in one order: the assignee's avatar and the team's pill, then
the due date, then the project's field values (`components/task_row.html`, `.task-row__meta`).
On a wide screen they are columns under the names Assignee, Due date and each field's (the
project's list, `projects/list.html`; My Tasks, `mine/list.html`), so the dates line up. On a
phone (B18) they are one wrapped line under the title, where an absent item takes no room, so
the date moves from row to row with what comes before it. Scanning a section for what's due
means reading every line.

**Reproduced** (2026-12-03, on base `1ebb682`) with a probe that drives Chromium at 375 by 812
with touch, on a project of 32 rows, one for each combination of assignee (none, one person),
team (none, a short name, two long names), due date (none, set) and field values (none, a
select and a number), and on My Tasks (`.local/row-meta-order/probe.py`, untracked; screenshots
beside it):

- **The date moves.** Its offset from the start of the line, over the 16 dated rows of the
  project: 0, 28, 46, 72, 143 or 169 px; it is the line's first, second or third item. With the
  longest team name (four rows) the pill fills the first line and the date drops to the second.
  My Tasks: 0, 28, 72 or 169 px, second or third, never first (each row there has an assignee or
  a team).
- **An undated row keeps an empty place for the date.** The due date's cell is drawn when empty,
  so on the phone's line it still takes a gap: a row with field values and nothing before them
  starts its line 8 px in, and on a row with an assignee or team the gap after them is 16 px
  where every other gap is 8 (6 between avatar and team).
- **Drawing the date first on the phone alone** (one injected rule, `--preview`) puts every
  dated row's date at 0 px, but every undated row then starts its line 8 px in: the empty place
  moves to the front.
- **Wide** (1280 px): a project's list names its columns Task name, Assignee, Due date, then the
  fields; My Tasks names Task name, Assignee, Due date.

**Where it came from:** the order and its phone line are the spike's. `09b58fd` (spike, "Projects,
sections and tasks in the list view") drew the assignee and team before the due date, as
`spec/spike-0.1.0/DESIGN.md` § List describes the row; `81f4309` (spike, "Responsive and
installable: phone layouts") folded those cells onto one line under the title, where an absent
item takes no room. Before `81f4309` there was no phone line to misplace the date:
`spike-0.1.0`.

## Outcome / vision

One order for a task's fields, wherever a list draws them: due date, then assignee and team, then
the project's fields. On a phone the date leads the line whenever there is one, so a thumb
scrolling a section reads the dates down one edge. On a wide screen the Due date column comes
first after the task, and the column names follow. A reader of `task_row.html` sees the order
once, as it is drawn and read; `column-order` (`issues/column-order.md`) later lets a project and
a person change it, starting from this default.

## Acceptance criteria (the contract)

- **R1** — In a project's list and in My Tasks, a task's due date SHALL come first among its
  fields, before its assignee and team and before the project's field values: on a wide screen
  as the first column after the task column, and on a phone as the first item of the line under
  the title (Q1). The order a screen reader meets them in SHALL be the order on screen.
- **R2** — WHILE wide, each column's name SHALL stay over its cells in the new order: Due date
  over the dates and Assignee over the assignees, in a project's list (with and without set
  widths, from `list-column-widths`) and in My Tasks. A width a person or project has set SHALL
  stay with its column.
- **R3** — WHILE on a phone (375 px, touch), every row with a due date SHALL show it at the start
  of the line under its title, at the same offset, whatever assignee, team and field values the
  row has (every combination of none or some of each, in a project's list and in My Tasks).
- **R4** — WHILE on a phone, a row without a due date SHALL keep no empty place for it: its
  line's first item SHALL start where a dated row's date starts, and every gap between two items
  on the line SHALL be the line's usual gap (Q2).
- **R5** — The row goldens (`tests/golden/rows/`, § Invariants 9) SHALL change only by the due
  date's place among a row's fields, the column names' order, and the spaces round the due
  date's text (an undated row's cell then holds nothing; Q2's sub-notes); what each item shows,
  and how it edits, opens and taps, SHALL not change.

## Non-goals (no-gos)

- Changing a list's column order by hand, for a project or a person: `issues/column-order.md`.
- A fixed slot on the phone's line that keeps an empty date's width (Q2).
- Leaving out the team pill under a team's own heading. It is a separate rule (what a grouping
  makes redundant), not this one (where a field sits): `issues/team-pill-under-team-section.md`.
- The pane's order (`task_detail.html`: assignee, team, due and start), the sort and group menus'
  order, and what the due date shows (relative words, the time, the overdue colour).
- How the phone's line wraps otherwise: a pill too long for the line still takes its own.

## Clarifications

- **Q1:** Does the new order hold on a wide screen too, or only on the phone's line?
  **A:** (a), the foreman's ruling, 2026-12-03: one order in both layouts, Due date, Assignee
  (and team), then the fields, and both headers follow. The maintainer asked on 2026-12-02 for
  this cycle to set the default order with the due date first (`issues/column-order.md`, "Why
  it was deferred"). Set widths stay with their column (R2), since widths are kept by each
  column's identity, never its place; tests that found a column by its place find it by its
  identity instead, never by weakening them.
  - (a) **Recommended.** Both. One order, drawn once by the row and followed by both headers
    (a project's list and My Tasks): Due date, Assignee, then the fields. A reader learns one
    rule; the reading order matches the screen in both layouts; the seed's outcome asks for it,
    and `column-order`'s seed builds its default on it ("the phone's line follows the same
    order"). It moves the wide Due date column one place left, which every wide viewer sees.
  - (b) The phone only: the line under the title draws the date first; wide columns stay
    Assignee, Due date. Smaller (no header or grid change), but two orders, and if done by
    reordering visually only, a screen reader on a phone hears the assignee first.
- **Q2:** On the phone's line, is "first when present" enough, or does an undated row keep an
  empty slot the width of a date, so what follows lines up too?
  **A:** (a), the foreman's ruling, 2026-12-03: first when present; an undated row's line starts
  with its next item, and the empty place's stray gap (R4) goes.
  - Sub-note (shaper, 2026-12-03): today an undated row's due date cell is drawn holding a
    space. On the phone's line it is still an item, with a gap beside it, and while it holds the
    space no selector can tell it from a date. So R4 needs that cell to hold nothing, and the
    goldens change there too; R5 names it. The readings agree.
  - Sub-note (planner, 2026-12-03): the cell is trimmed for every row, so a dated row's text loses
    the spaces round it in the goldens as well (`Saturday`, not ` Saturday `); R5 says so. Nothing
    drawn changes. The readings agree.
  - (a) **Recommended.** First when present, as the seed suggests: an undated row's line starts
    with its next item (R4). The date's own width varies ("Today", "Sunday 14:00", "Mar 3, 2027"),
    so a fixed slot would not line up what follows either, and it spends phone width on
    nothing.
  - (b) A fixed slot: an undated row keeps a blank the width of the widest date.

## Related materials

- Seed: [`issues/row-meta-order.md`](../../issues/row-meta-order.md); ROADMAP entry "Put the due
  date first in a task's fields".
- Neighbours: `spec/list-wide-columns/`, `spec/list-column-widths/` (Q5 names this cycle as Part
  I), `issues/column-order.md` (Part II).
- Source: `src/cairn/web/templates/components/task_row.html` (`.task-row__meta`),
  `src/cairn/web/templates/projects/list.html` and `mine/list.html` (`.list__head`),
  `src/cairn/web/static/css/cairn.css` (the list's `--cols` grids; the phone's `.task-row__meta`
  line under `@media (max-width: 719.98px)`).
- Spike: `spec/spike-0.1.0/DESIGN.md` § List (the row's order).
