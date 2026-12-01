# GOAL — Settle editing rights before rendering

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** rights-before-render
- **kind:** refactor
- **appetite:** small

## Problem

Every edit control a page draws asks the editing rule (B19) whether the viewer may use it.
Templates ask through the `can_edit(id, kind)` global (`src/cairn/web/http.py:177`, registered
in `src/cairn/web/__init__.py:80`), and each new question is a SQLite read made while the
template renders. Answers are kept for the request (`http.py:189`), so a repeated question is
free, but every task row is a new target: `components/task_row.html:12` asks
`can_edit(task.id, "task")` for each row, and the rule answers that with a visibility check and
up to two more lookups, one of them a recursive walk up the task's parents
(`src/cairn/db/editing.py`, `_HOLDS`). A project's list, a team's page and My Tasks therefore
spend reads on rights in proportion to their rows, and spend them in the middle of rendering
rather than in the handler that chose the rows.

That cost was accepted for the spike, where one rule in one place mattered more than the count
at a committee's size (§ Invariants 2 records it as a known limitation). The list-view work
queued after this cycle multiplies rows: groups add a header and an add-task row per group,
and subtasks expand into full, editable rows under their parent. Building those on a read per
row would grow the cost with every level, and spread rights reads further through the
templates. This is pre-existing behaviour, not a defect: today's answers are right, only how
often and when they are read is at issue.

## Outcome / vision

A page that draws task rows has every editing answer it needs before its template runs: the
handler asks the rule once for the rows it is about to draw, and the template reads the
answers. The rule itself stays one rule in `cairn.db.editing`; how many targets it answers at
once changes, not what it says. Nobody using Cairn sees any difference.

What later cycles can rely on, so they extend this rather than re-open it:

- **Any task a page draws has its answers ready,** whether it is a top-level row or a subtask
  under an expanded parent, and a subtask's answer is its parent's rule applied to it, exactly
  as `can_edit` gives it today. Adding rows to a page (a subtask level, a group's rows) means
  adding their ids to what the handler asks about, never a new read in a template.
- **The page's project rights are settled once** and reachable from any part of the page, so
  a group header's add-task row decides whether it exists from the same answer the section's
  add row uses.
- **A fragment that redraws a row** (after an edit, or out of band) gets its answers the same
  way, so a row looks the same whether it came with the page or alone.

## Acceptance criteria (the contract)

- **R1** — WHEN a project's list, a team's page or My Tasks renders N task rows, the SQLite
  statements spent deciding editing rights SHALL be the same in number for N = 2 and N = 40 rows
  of the same mix (top-level tasks and subtasks, editable and view-only).
- **R2** — WHILE a project's list, a team's page or My Tasks renders, or a fragment redraws a
  task row, no SQLite statement SHALL run to decide an editing right that the page or the row
  draws from (on a project's list that includes its header, its add rows and its columns'
  "Edit field…" items). Which other templates this covers is settled by Q1.
- **R3** — For every person, every task and every action a row is drawn from, the answer the
  page uses SHALL equal `cairn.db.editing.can_edit`'s for the same person, target and action,
  including subtasks (which inherit their parent's assignee and team), tasks in several
  projects, private projects, admins and people who can't see the task.
- **R4** — For the same data and viewer, the project list, team page and My Tasks, and each
  fragment that redraws a row, SHALL render the same HTML as the base the branch lands on
  (`main` before this cycle's first build commit), whitespace aside. Since one set of templates serves every width (B18), the phone width is
  unchanged too, and so are the view-only marks a row and a page show: the dotted checkbox,
  plain-text values and cells, the absent grip, the "View only" pill and the absent add rows.
- **R5** — Every editing answer, for a route or for a page, SHALL come from `cairn.db.editing`;
  no template, handler or other module SHALL decide who may edit, and no template SHALL test an
  assignee, team, owner or admin flag to decide whether to draw an edit control.
- **R6** — `tests/test_editing.py` SHALL still walk every unsafe route and fail on one that
  doesn't ask the rule, and SHALL pass, with no route left out of the walk.
- **R7** — § Invariants 2 in `AGENTS.md` SHALL say how pages get their editing answers, and
  SHALL no longer list rights read during rendering as a known limitation for what this cycle
  covers.

## Non-goals (no-gos)

- **No change to the rule.** Who may do what stays exactly as B19 and `cairn.db.editing`'s
  docstring say; no new action, no changed answer, no new refusal wording.
- **No visible change,** at any width or theme: no new control, mark or layout.
- **No schema change** and no migration.
- **Other per-row reads.** Statements a list spends on anything other than rights (homes,
  field values, counts) are out of scope; if the plan finds one that grows with rows, it goes
  in a seed.
- **The list-view features themselves:** sort, groups, subtask rows and the team field are
  cycles 4–7. This cycle only leaves the shape they extend.
- **The API and the MCP:** they ask `editing.require` per write and draw nothing, so they are
  untouched.

## Clarifications

- **Q1 (2026-12-01, resolved: A):** how far does "settled before rendering" reach? **Ruled (A),
  foreman, small-seed gate: the three list pages in full and every fragment that redraws a row;
  the rest keep asking during render, with a seed filed for them.**
  Task rows are what grows with a page and what cycles 5–7 multiply. Other templates also ask
  the global during rendering: the task pane (four actions on one task), each comment's edit
  control, attachments, the project form, and the field picker.
  - **A. The list pages and their rows** (the three list pages, whole, and every fragment that
    redraws a row; the pane's own controls are not a row). The other templates keep asking as
    they do now; the build files a seed for them, and § Invariants
    2's known-limitation line is narrowed to point at it. Appetite stays small.
  - **B. Every template.** No template reads SQLite for rights; the global is gone, and every
    handler that renders an edit control settles its answers first. Touches some twenty call
    sites and more handlers, and `http.py` and `web/__init__.py` (both on the human-gated
    list); appetite becomes big.
  - **Recommended: A.** It is what the list-view directive requires and what the seed's
    criteria name. The pane and comments draw a handful of targets, so their reads don't grow
    with a list, and B can follow as its own cycle once A has shown the shape.

## Related materials

- Seed: [`issues/rights-before-render.md`](../../issues/rights-before-render.md)
- Design: `spec/spike-0.1.0/DESIGN.md` → B19 and § Editing (the rule and the five view-only
  marks), B18 (one set of templates for every width).
- Profile: `AGENTS.md` § Invariants 2 (Editing), 4 (`http.py`, `web/__init__.py`), 8 (The
  interface); the high-blast-radius list names `src/cairn/db/editing.py`, `src/cairn/web/http.py`
  and `src/cairn/web/__init__.py`.
- Source: `src/cairn/db/editing.py` (`can_edit`, `_HOLDS`, `_EDITS_A_HOME`);
  `src/cairn/db/visibility.py` (`can_see_task`, which the rule asks first);
  `src/cairn/web/http.py:177` (the template global and its per-request answers);
  `src/cairn/web/templates/components/task_row.html:12-13`, `field_cell.html:6`,
  `field_value.html:8`, `check.html:4`, `section.html`; the rows' pages
  `projects/list.html`, `teams/team.html`, `mine/list.html`; row fragments `tasks/changed.html`,
  `attachments/changed.html`, `components/task_detail.html:136`, `src/cairn/web/routes/tasks.py:247`.
- Tests: `tests/test_editing.py` (`test_every_write_route_asks_can_edit`,
  `test_editing_queries_use_indexes`, `test_a_non_editor_reads_plain_text`).
- Queue: lands third, after `field-library-activity` and `mcp-field-tools`, with which it shares
  no path. `team-field` (4) adds a cell type beside `field_cell.html`; `list-sort` (5),
  `section-groups` (6) and `subtask-rows` (7) draw their rows and add rows from the answers this
  cycle settles (Outcome → What later cycles can rely on).
