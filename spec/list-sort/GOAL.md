# GOAL — Sort the list, and remember each person's view

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** list-sort
- **kind:** feature
- **appetite:** big. It adds a schema change on a human-gated path (a migration for the project
  default and the per-person store), a new header control, and a sort parameter across the
  coupled `/api/v1` and MCP pair.

## Problem

A project's list shows its tasks in one order only: the one its editors dragged them into. A team
that works to deadlines reads its list by due date, and today it can't. Nothing sorts the list,
and nothing remembers how a person likes to see a project, so everyone sees the same order on
every device whether it suits them or not.

The next two list cycles need the same thing underneath: `section-groups` adds a group level
inside sections and `subtask-rows` adds rows that expand, and both need a person's choices and
collapsed state kept per project, on the server. This cycle builds that store with sort as its
first setting.

## Outcome / vision

A person opens a project and sees it as today: the manual order its editors dragged it into.
A control in the header says whether the list is sorted and lets them pick a sort, such as
soonest-due first within each section with undated tasks at the bottom, or clear it; on a wide
screen they can also click a column's name. Their choice is theirs: it follows them from the
desktop to the phone, it doesn't change anyone else's list, and one click puts them back on the
project's view. A project's editors decide what that view is: the manual order unless they pick a
sort for it. The upgrade moves no project's tasks, and sorting never loses the dragged order.

The per-person store is shaped so that `section-groups` (group, collapsed sections and groups)
and `subtask-rows` (expanded subtasks) add their settings to it without a second store or a
second migration of the same kind. The plan shows how.

Each PR's question carries screenshots of a sectioned list sorted by due date, at desktop and
phone widths, light and dark. Groups and expanded subtasks join those screenshots in their own
cycles.

## Acceptance criteria (the contract)

"The list" is a project's list view (`/p/{id}`). "Columns" are the ones it shows today: the task
name, the assignee, the due date, and the project's custom fields.

- **R1** — The list SHALL show either no sort, which is the manual order, or exactly one sort, by
  one of: due date; title; assignee; owning team; start date; created; completed; or any one of
  the project's custom fields. Every sort SHALL take a direction, ascending or descending.
- **R2** — WHILE a sort is on, the list SHALL order tasks by it ascending as
  follows, and in the reverse order descending: due date by date, then time, as My Tasks orders
  them; title, assignee, owning team, and person or team field values by the name shown, ignoring
  letter case; number fields numerically; date and date-and-time fields, start, created and
  completed chronologically; single selects in the field's option order; multi selects as
  Clarification Q6 settles.
- **R3** — WHILE a sort is on, a task with no value for it SHALL come after every
  task that has one, ascending and descending alike.
- **R4** — WHILE a sort is on, sections SHALL keep their own order, with the tasks
  in no section first, and the sort SHALL order the tasks within each, as Clarification Q2
  settles; no task SHALL be shown outside its section.
- **R5** — WHILE no sort is on, the list SHALL show the manual order, the dragged order it shows
  today, and the project's editors SHALL drag tasks as they do today.
- **R6** — WHILE a sort is on, no task row SHALL show a grip or start a drag, at any width and for
  any viewer. Clearing the sort SHALL show the same manual order as before the sort was picked:
  sorting never changes the stored dragged order. Dragging sections is unchanged.
- **R7** — WHILE the list is sorted by a key that is one of its columns, that column's header SHALL
  show an arrow pointing in the sort's direction, and no other header SHALL show one. WHEN a
  person clicks or taps a column's name in the header, the list SHALL sort by that column,
  ascending; WHEN they do so on the column already sorted, the direction SHALL reverse. This
  holds for every viewer, view-only included, and a project editor SHALL still reach each custom
  field's column menu.
- **R8** — The project header SHALL show every viewer, view-only included, a control beside the
  view-only pill (or where it would be) that names the current sort and its direction, or says the
  list is in manual order when no sort is on, and opens a chooser of every sort in R1 and both
  directions. WHILE a sort is on, the chooser SHALL also offer clearing it, back to the manual
  order. At phone width, where column headers are hidden,
  the control SHALL stay in the header as a target at least 44 px each way, and the header SHALL
  not scroll sideways.
- **R9** — WHEN a person picks, changes or clears the sort, by the control or a column header,
  the change SHALL
  apply only to that person's view of that project; it SHALL be kept on the server, so the same
  person sees it on their next load in any browser or device; every other person's list SHALL be
  unchanged; and it SHALL need no editing rights and write no activity row.
- **R10** — WHILE a person has their own sort setting for a project (a sort they picked, or a
  sort they cleared), the control SHALL offer "Reset to the project's view"; WHEN they choose it,
  their list SHALL show the project's default view, sorted or manual, and follow later changes to
  it. WHILE they have none, the reset SHALL not be shown.
- **R11** — WHERE the viewer is one of the project's editors (B19), the control SHALL let them make
  the current sort, or no sort, the project's default view; every person without their own sort
  setting SHALL see it on
  their next load; and the change SHALL write one activity row on the project (who, when, before
  and after). For anyone else that action SHALL not be rendered at all (no disabled control), and
  a request to make it SHALL be refused with 403 naming the rule.
- **R12** — Every project's default view, for projects that exist when this ships and projects
  made after, SHALL be the manual order with no sort, until an editor picks one (R11). The upgrade
  SHALL change no project's order: each list shows the same tasks in the same order before and
  after it.
- **R13** — WHEN `GET /api/v1/projects/{id}/tasks` or the MCP's `list_tasks` is given an optional
  sort (a sort from R1 and a direction, or `manual` for the manual order), it SHALL return the
  tasks in the order R2–R5 give. Without one, it SHALL return them in the caller's own view, as
  Clarification Q4 settles: the manual order unless the caller or the project has picked a sort.
  IF the sort names an unknown
  key, or a field that isn't one of the project's columns, THEN it SHALL refuse with an error that
  names the sort and reads the same whether or not such a field exists elsewhere. `docs/api.md`
  and `docs/mcp.md` SHALL describe the parameter.
- **R14** — IF a person reads or changes view settings for a project they can't see, THEN Cairn
  SHALL answer 404, as for a project that doesn't exist.

## Non-goals (no-gos)

- Group by a field, collapsed sections and groups, and a group parameter on `list_tasks`:
  `section-groups`. This cycle's control and store leave room for them; they don't draw them.
- Subtasks in the list, and the order subtasks take there: `subtask-rows`.
- Sorting My Tasks, a team's page, or the task pane's subtask list: they keep their fixed orders.
- Reading or writing view settings through `/api/v1` or the MCP. Only `list_tasks` and its route
  take a sort.
- A second sort key chosen by the person, filters, or saved views with names.
- "Show completed" stays the URL toggle it is today; it doesn't join the store.
- Sorting sections themselves: they keep their dragged order.

## Clarifications

- **Q1:** Does "due date by default" change every existing project's current manual order on
  upgrade? **A:** Yes. Every project, old and new, starts with due date ascending as its default
  view. No stored order is lost (R6), and an editor gets the old order back by making manual the
  project's view. (Not chosen: existing projects keep manual and only new ones start at due
  date.) (resolved 2026-12-01)
  - **Amended 2026-12-01, re-ruled at the gate; this replaces the ruling above.** **A:** No.
    Every project, existing and new, starts on the manual order: today's dragged order, stored and
    edited by the project's editors as now. A sort applies only when someone picks one; with no
    sort, or after a sort is cleared, the list shows the manual order. Due date is one of the sort
    choices, not the default. R1–R6 and R8–R13 follow this.
- **Q2:** How does sort apply within sections, and what breaks ties? **A:** Sections stay first.
  Each section, and the no-section tasks above them, is sorted on its own; tasks with equal values
  keep their dragged (manual) order among themselves. (Not chosen: ties by creation order.)
  (resolved 2026-12-01)
- **Q3:** Is a person's own view one whole override, or one per setting? **A:** Per setting. A
  person's sort is theirs once they change it; any setting they haven't changed (the group, once
  `section-groups` adds it) follows the project's default. "Reset to the project's view" drops all
  of their own settings for that project. (Not chosen: one whole override copied on first change.)
  (resolved 2026-12-01)
- **Q4:** In what order do `/api/v1` and `list_tasks` return tasks when no sort is given? **A:**
  The order the key's owner sees in the list: their own sort if they have one, else the project's
  default, so "in list order" keeps meaning what it says. (Not chosen: always the project's
  default; always manual.) (resolved 2026-12-01)
- **Q5:** Under a sort, when a task's sorted value is edited in place, or a task is added, does its
  row move at once? **A:** No. The row stays where it is until the list next loads (a reload, a
  sort change, the completed toggle); a task added from a section's add row appears at that
  section's end until then. (Not chosen: move on save.) (resolved 2026-12-01)
- **Q6:** How does a multi select sort, when a task can hold several options? **A:** By its
  earliest chosen option in the field's option order, then by the next, and so on. (Not chosen:
  multi selects not offered as keys.) (resolved 2026-12-01)
- **Size:** 14 acceptance criteria against the shaping rule's ~8–10. **A:** Accepted as one cycle,
  no split: sort, the store that keeps it, and the `list_tasks` parameter are one deliverable.
  (resolved 2026-12-01)

## Related materials

- Seed: [`issues/list-sort.md`](../../issues/list-sort.md)
- The maintainer's list-view request of 2026-12-01, item 2 and its "where sort and group live"
  and "for every cycle" paragraphs.
- Depends on, in landing order: `field-library-activity` (its migration takes the next number
  first; this cycle's migration follows whatever has landed), `mcp-field-tools` (edits
  `src/cairn/web/mcp.py`, `docs/mcp.md` and `/api/v1` beside R13), `rights-before-render` (the
  new controls read the rights settled once per page, not a read per row), `team-field` (a team
  field is one more sort key under R1–R2).
- Followed by: `section-groups` (group, collapse, the control's "Grouped by …" half, the group
  parameter) and `subtask-rows` (expanded rows, subtask order), both on this cycle's store.
- Anchors on `main` at 63cb502:
  - the route and its context: `src/cairn/web/routes/projects.py` (`project_view`,
    `list_context`);
  - the list query and its position order: `src/cairn/db/tasks.py` (`LIST_QUERY`,
    `for_project`), with `tests/test_projects.py`'s EXPLAIN QUERY PLAN check on it;
  - the templates: `src/cairn/web/templates/projects/list.html` (header, view-only pill, column
    header), `components/section.html` and `components/task_row.html` (the grips);
  - drag: `src/cairn/web/static/js/cairn.js` (`sortables`), and `.list__head` hidden at phone
    width in `src/cairn/web/static/css/cairn.css`;
  - the API and MCP: `src/cairn/web/api/read.py` (`project_tasks`, `tasks_of_project`),
    `src/cairn/web/mcp.py` (`list_tasks`), `docs/api.md`, `docs/mcp.md`;
  - the schema: `src/cairn/db/migrations/` (a new migration; human-gated path, § Invariants 3).
- Rules: `AGENTS.md` § Invariants 1 (visibility), 2 (editing, B19, activity), 3 (additive
  migrations), 7 (the MCP), 8 (the interface, B18).
