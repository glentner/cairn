# GOAL — Let the list scroll sideways, with the task column pinned and columns sized to their content

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** list-wide-columns
- **kind:** feature
- **appetite:** small · *one layout change to a project's list (its CSS grid, the widths the server
  sets on it) and one browser smoke step. Draggable widths (`issues/list-column-widths.md`) and
  the redraw-and-morph refactor (`issues/list-region-refresh.md`) follow it as their own cycles.*

## Problem

A project with real fields outgrows its list. Each field column has a fixed width by its type
(`fields.WIDTHS` in `src/cairn/db/fields.py`: 120 px for a single select, 152 px for text, 116 px
for a person), whatever its labels are, so select pills, team and person names are cut short even
when the screen has room. A list without field columns is capped at 1080 px (`.list` in
`src/cairn/web/static/css/cairn.css`), so a wide screen leaves its right side empty.

A list with field columns already lifts that cap and, once its columns need more than the view,
scrolls sideways inside the view with the column names sticky at the top (`.list--fields`, since
custom fields). But the whole row scrolls: the checkbox and the title go off the left edge, and
past the second or third field nobody can tell which task a cell belongs to. Meanwhile the title
column is squeezed to its floor before any of that happens.

The maintainer raised it on 2026-12-02, after a project imported from another tracker filled the
list.

## Outcome / vision

On a desktop or a tablet, a project's list uses the width it is given and reads like a
spreadsheet. When its columns need more room than that, it scrolls sideways:

- the task column (the grip, the checkbox, the subtask chevron, the title) stays pinned at the
  left, so you always know which row you are on;
- the column names stay pinned at the top, as they do now;
- each field column starts wide enough for what it holds: a select, team or person column from
  its longest label, up to a cap; dates, date-times and numbers at their natural fixed widths; free
  text at a plain default.

A phone keeps today's layout, where field cells are hidden. The widths become one thing the server
computes per column, which is where the next cycle's dragged widths will slot in.

## Acceptance criteria (the contract)

- **R1** — WHEN a project's list at desktop or tablet width (720 px and up) has columns that need
  more width than the view, the list SHALL scroll sideways, and WHILE it is scrolled, the task
  column (grip, checkbox, subtask chevron and title) and the row of column names SHALL stay in
  view, the task column over the cells that pass under it.
- **R2** — A single-select, multi-select, team or person column SHALL start wide enough to show its
  longest label (an option, a team's name, a person's name) whole, up to a cap. A label longer than
  the cap SHALL end in an ellipsis, SHALL show in full on hover, and SHALL be the full text in the
  cell's accessible name.
- **R3** — A date, date-time or number column SHALL keep a fixed width by its type, and a text
  column a fixed default width, as today; their values SHALL not be cut shorter than they are on
  `main`.
- **R4** — At desktop and tablet width, a project's list SHALL fill the width of its view, with or
  without field columns; there SHALL be no fixed cap narrower than the view. The task column SHALL
  keep a floor width so a title stays readable, however many fields the project has.
- **R5** — At phone width (375 px), a project's list SHALL look and behave as it does on `main`:
  field cells hidden, and nothing scrolls sideways (list-sort R8, section-groups R13 and
  subtask-rows R8 hold).
- **R6** — Inside a list scrolled sideways, section and group headers, add rows, subtask rows and
  dragging a task SHALL work as they do on `main`, and a section's or a group's name and its add
  row SHALL stay in view at the left, as the task column does.
- **R7** — A browser smoke step SHALL show R1, R2 and R6 at a desktop width, on a project whose
  field columns need more than the view, with the console free of errors.

## Non-goals (no-gos)

- Dragging a column to a width, and keeping a person's or a project's widths
  (`issues/list-column-widths.md`).
- Redrawing the list after an edit by a morph (`issues/list-region-refresh.md`).
- My Tasks and a team's page: they have no field columns and need nothing from this contract. They
  may share the uncapped list if that is the simpler code, and the plan says which.
- Sizing a column to its own name: a long column name ends in an ellipsis, as today.
- Sizing a text, number or date column to its values.
- Any change at phone width.

## Clarifications

- **Q:** The seed says the list "is capped at 1080 px" and "never grows past its cap". Does that
  still hold on `main` 9f100dc? — **A:** Only for a list without field columns. `.list--fields`
  already sets `max-width: none` and a `min-width`, so a list with fields grows to the view and
  scrolls sideways inside `.view` with a sticky header. What's missing is the pinned task column and
  content-sized widths. Problem is written against `main` (confirmation read, 2026-12-02).
- **Q:** The seed says smoke step 14 and subtask-rows' layout checks assert "no sideways scroll"
  and change on purpose. Which contracts does this reverse? — **A:** None. Every earlier "no
  sideways" contract is at phone width (list-sort R8, section-groups R13, subtask-rows R8), and R5
  keeps them. The desktop `no_sideways` check in `tests/browser/subtasks.py` measures the document,
  which doesn't scroll while `.view` is the scroller; the plan confirms it still holds and changes
  it only if the layout makes it measure the wrong thing (confirmation read, 2026-12-02).
- **Q:** Does R4's "not capped" cover a project's list without field columns? — **A:** Yes, by the
  seed's own words ("On a desktop or tablet, the list uses the width it is given"; R3 "The list
  SHALL NOT be capped narrower than the window"), which don't limit it to lists with fields
  (settled from the seed, 2026-12-02).
- **Q:** Does a section's or group's header stay in view when the list scrolls sideways? — **A:**
  Its name and its add row do, by the seed's reason for pinning the task column ("so you always
  know which row you are on") and its R5 ("work as they do today, inside the scrolled list"): a
  header whose name scrolled away would be an empty strip (settled from the seed, 2026-12-02).
- **Q:** "Free text gets a plain default with a cap": sized to its values? — **A:** No. A text
  value runs to 1000 characters, so sizing to values would put every text column at the cap; a
  fixed default is the plain reading (settled from the seed, 2026-12-02).
- **Q:** R5 says "field cells hidden". Is that what a phone shows on `main`? — **A:** Not
  exactly: on `main` a phone row hides its empty cells and shows the filled ones as pills on the
  line under its title. R5's governing words are "as it does on `main`", and that layout is what
  it holds (plan, 2026-12-02, from the plan's adversarial review).
- **Q:** Does a column's name count toward its width? — **A:** No: the seed sizes a column from its
  longest *label*, and a column name already ends in an ellipsis with its full name on hover
  (settled from the seed, 2026-12-02).
- **Q:** Review cycle 1's F1 (keyboard focus can land on a cell under the pinned task column):
  fix here, or defer? — **A:** Deferred to `list-column-widths` as a must-fix there. A
  `scroll-padding-inline-start` on the view fixes it by construction once that cycle gives the
  task column a CSS width; a script written now would be thrown away. The seed
  `issues/list-wide-columns-focus-under-pin.md` and its `ROADMAP.md` entry stay, and
  `issues/list-column-widths.md` names it in its Notes (foreman's ruling at review, 2026-12-02).
- **Q:** Review cycle 1's F2 (the team-pill seed's note gets the pane wrong) and F3 (the README
  and `docs/architecture.md` describe the smoke without step 18)? — **A:** A spot fix in this
  cycle: the note corrected and its stale width re-anchored, both docs updated with step 18 and
  its port, and step 18's medium-width comment corrected (foreman's ruling at review,
  2026-12-02).
- **Q:** Does R1's "the task column over the cells that pass under it" want a visible edge? —
  **A:** Yes: a subtle static hairline on the pinned task column's right edge, the token the list
  uses for its row dividers, in both themes, so cells sliding under it read as passing beneath.
  No script that tracks the scroll (foreman's ruling at review, 2026-12-02).
- **Q:** The review's seeded observations? — **A:** S2 (the project header scrolls off sideways
  with a wide list) is filed as `issues/list-header-scrolls-off.md`, in `ROADMAP.md` Part I right
  after the column widths. S1 (the smoke's console gate misses `console.error`) is filed as
  `issues/smoke-console-error.md`, noting that `list-region-refresh`'s plan is taking it on. The
  widths note went to that cycle's plan and is not filed here (foreman's ruling at review,
  2026-12-02).

## Related materials

- Seed: `issues/list-wide-columns.md` (its Notes carry the maintainer's lean: widths computed on
  the server from every label a column can hold, set as `--field-cols`, with no measuring in the
  browser).
- Next cycles: `issues/list-column-widths.md`, `issues/list-region-refresh.md`.
- Earlier contracts: `spec/list-sort/GOAL.md` (R8), `spec/section-groups/GOAL.md` (R13),
  `spec/subtask-rows/GOAL.md` (R8).
- Anchors: `src/cairn/db/fields.py` (`WIDTHS`, `Field.width`), `src/cairn/web/templates/projects/list.html`
  (`--field-cols`, `--fields-w`), `src/cairn/web/static/css/cairn.css` (`.list`, `.list--fields`,
  the 720 px subtask lead, the 1100 px pane and container rules).
- Design: `spec/spike-0.1.0/DESIGN.md` B11 (custom fields), B18 (every width).
