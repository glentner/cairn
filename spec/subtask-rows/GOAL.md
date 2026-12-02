# GOAL — Subtasks that expand in the list

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** subtask-rows
- **kind:** feature
- **appetite:** big · *a new row state across the list query, the row partial, the list's script,
  the pane's out-of-band updates, the per-person view store and the phone layout, built on three
  earlier cycles (`rights-before-render`, `list-sort`, `section-groups`).*

## Problem

A project's list shows top-level tasks only: `LIST_QUERY` (`src/cairn/db/tasks.py`) filters
`t.parent_id IS NULL`, and a row with subtasks shows just a done/total count after its title
(`components/task_row.html`). The subtasks themselves live in the detail pane
(`components/task_detail.html` → `components/subtask.html`), as a checkbox, a title and an avatar.
Their dates, owning team and field values can be read and changed only by opening each subtask in
turn. A team that breaks its work into subtasks can't see or work through that breakdown from the
list, which is where the rest of its work happens.

Subtasks are already tasks with a `parent_id`. Each carries a copy of its parent's homes, so the one
visibility rule covers it (B8), and its editing rule inherits its parent's (B19, `editing.py`
`_HOLDS`). Nesting has no depth limit today: a subtask's pane offers "Add subtask…" too.

## Outcome / vision

A task with subtasks opens in place, like a folder in a file list: its subtasks appear beneath it,
indented, carrying the same columns as every other row, and anyone who may change a subtask changes
it right there, exactly as they would a top-level task. Nothing about the list's shape changes for
someone who never expands anything: sections, groups and sort read as before, and rows with and
without subtasks keep their checkboxes in one column. Each person's open rows stay open for them on
every device, and no one else's view moves.

Evidence for the gate, as the request asks of every list-view cycle: the PR's `question` carries
screenshots of a sectioned, grouped, sorted list with one task expanded, at desktop and phone
widths, light and dark.

## Acceptance criteria (the contract)

- **R1** — WHERE a task in a project's list has live subtasks, its row SHALL show a chevron button
  before its checkbox and its done/total count of direct subtasks. A row with no subtasks shows
  neither, and its checkbox stays in line with the checkboxes of rows that have one. Every person
  who can see the project gets the chevron, view-only or not.
- **R2** — WHEN a person activates a chevron, the list SHALL show that task's subtasks directly
  beneath it, each one indent step further in than its parent, as full rows with the project's
  columns (assignee and team, due date, and the project's field columns), and activating it again
  SHALL hide them. A row starts collapsed until its person expands it. The chevron SHALL expose its
  state to assistive technology (expanded or collapsed), and `j` / `k` SHALL walk the shown subtask
  rows in the order drawn.
- **R3** — Each subtask row's title, checkbox and field cells SHALL be controls exactly where the
  editing rule lets the viewer change that subtask's content, and plain text with the view-only
  marks otherwise (B19, § Invariants 2). The rule is today's, asked for the subtask itself:
  everyone who may change its parent may change it, and so may its own assignee and owning team
  (Q4). A change made there SHALL be refused, logged and answered as the same change made in the
  pane is. A subtask row never shows a drag grip.
- **R4** — WHEN a subtask is completed, reopened, renamed, added or trashed, from its row or from
  the pane, its parent's count and, where the parent is expanded, the subtask's row SHALL show it
  without a reload, as a top-level row does today.
- **R5** — Subtasks SHALL appear only beneath their parent: never as top-level rows, and never in a
  section or group of their own, whatever their own section or grouped value (`section-groups`).
  Every level expands: a subtask with subtasks of its own SHALL carry its own chevron and count,
  and the indent SHALL grow one step per level up to four steps at desktop width and two at phone
  width, then hold (Q1). Subtask rows SHALL follow the list's "Show completed" toggle as top-level
  rows do: with it off, completed subtasks are hidden while the count still reads done/total, and
  a subtask under a hidden, completed parent is hidden with it (Q2).
- **R6** — WHILE the view's sort is other than manual, a parent's subtasks SHALL be ordered among
  themselves by the view's sort key and direction, with empty values last (`list-sort`). WHILE it
  is manual, they SHALL keep the order the pane lists them in, oldest first, and can't be dragged
  (Q5).
- **R7** — Which rows are expanded SHALL be kept per person and per project on the server
  (`list-sort`'s view store), so a reload, a direct load of the project's URL, and the same person
  on another device show the same rows expanded, and another person's list is unchanged. IF a
  person asks to expand, or to remember as expanded, a task they can't see, THEN the answer SHALL
  be 404, as for a missing task (§ Invariants 1).
- **R8** — At phone width (375 px), the chevron's touch target SHALL be at least 44 × 44 px, the
  indent per level SHALL be smaller than at desktop width, and the page SHALL not scroll sideways
  with the deepest expandable level showing (B18).
- **R9** — The reads a list page, or an expansion, makes to decide editing rights SHALL not grow
  with the number of subtask rows it draws (the measure `rights-before-render` sets for top-level
  rows).
- **R10** — WHERE a parent is expanded and the viewer may change that parent's content (B19), an
  "Add subtask…" row SHALL close its subtask rows; WHEN a title is entered there, the new subtask
  SHALL appear as a row beneath the parent, and the parent's count SHALL update. WHERE the viewer
  may not, the row SHALL be absent. The section's add-task row SHALL still add a top-level task
  (Q3).

## Non-goals (no-gos)

- Dragging subtask rows: no reordering by drag, no reparenting, no promoting a subtask to a
  top-level task or demoting a task into a subtask.
- My Tasks and team views: My Tasks already lists subtasks flat, naming their parent; neither view
  changes.
- `/api/v1` and the MCP: `get_task` already returns subtasks, and `list_tasks`'s sort and group
  parameters belong to `list-sort` and `section-groups`. No new API field or tool.
- An expand-all or collapse-all control.
- Filters beyond the existing "Show completed" toggle.
- Moving section or group folding into the view store (`list-sort` and `section-groups` own it).
- A project-level default for which rows start expanded.

## Clarifications

- **Q:** How deep do rows expand? Nesting is unbounded today. — **A:** every level expands, each
  subtask with subtasks carrying its own chevron and count; the indent grows one step per level up
  to four steps at desktop width and two at phone width, then holds, so a deep title keeps room.
  Not one level only, and not an uncapped indent. (resolved 2026-12-01, at the gate, as
  recommended)
- **Q:** Which subtasks show under an expanded parent? — **A:** they follow the list's "Show
  completed" toggle as top-level rows do: with it off, completed subtasks are hidden (the count
  still reads done/total), and an open subtask under a hidden, completed parent is hidden with it,
  reachable through the pane or My Tasks. Not every subtask whatever the toggle. (resolved
  2026-12-01, at the gate, as recommended)
- **Q:** What is the add-task affordance inside an expanded parent? — **A:** an "Add subtask…" row
  closes each expanded parent's subtask rows, present only where the viewer may change the
  parent's content and absent otherwise, adding through the route the pane already uses; the
  section's add-task row still adds a top-level task. Written out as R10. (resolved 2026-12-01, at
  the gate, as recommended)
- **Q:** Whose editing rule does a subtask row follow? The request says "under the same
  permissions as the parent task"; today's rule (DESIGN B19, `editing.py`) lets a subtask be
  changed by everyone who may change its parent *plus* its own assignee and owning team. — **A:**
  keep today's rule, asked for each subtask; no change to `editing.py`. Not a narrowing to exactly
  the parent's rule. (resolved 2026-12-01, at the gate, as recommended)
- **Q:** What does the manual sort mean for subtask rows, which have no list order of their own?
  — **A:** they keep the pane's order, oldest first, and can't be dragged; no stored order and no
  change to positions. (resolved 2026-12-01, at the gate, as recommended)
- **Q:** Ten R-IDs sit at the size breaker; one cycle or a pilot and follow-ups? — **A:** accepted
  as one cycle. (resolved 2026-12-01, at the gate)

## Related materials

- Seed: `issues/subtask-rows.md`
- Source: the maintainer's list-view request of 2026-12-01, item 4, and what it asks of every
  list-view cycle.
- Depends on, in landing order: `rights-before-render` (cycle 3: rights settled once per page, R9),
  `list-sort` (cycle 5: the per-person view store, R7, and the sort key, R6), `section-groups`
  (cycle 6: groups within sections, R5). `team-field` (cycle 4) only adds a column type, which
  subtask rows draw like any other.
- Design: `spec/spike-0.1.0/DESIGN.md` → Editing (B19, "subtasks (which inherit their parent's
  rule)"), Interface → List, B18.
- § Invariants 1, 2 and 8 in `AGENTS.md`.
- Anchors on `origin/main` (63cb502): `src/cairn/db/tasks.py` (`_ROW_COLUMNS`, `LIST_QUERY`,
  `subtasks()`, `create()`); `src/cairn/db/editing.py` (`_HOLDS`);
  `src/cairn/web/routes/tasks.py` (`add_subtask`, the row/pane/subtask out-of-band answers);
  `src/cairn/web/templates/components/task_row.html`, `subtask.html`, `section.html`,
  `task_detail.html`; `src/cairn/web/static/js/cairn.js` (row selection, section folding, drag).
