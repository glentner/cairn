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

A person opens a project and sees its tasks soonest-due first within each section, undated ones
at the bottom. A control in the header says how the list is sorted and lets them change it; on a
wide screen they can also click a column's name. Their choice is theirs: it follows them from the
desktop to the phone, it doesn't change anyone else's list, and one click puts them back on the
project's view. A project's editors decide what that view is. Manual sort is the list as it is
today, dragged into order, and the dragged order is never lost by sorting.

The per-person store is shaped so that `section-groups` (group, collapsed sections and groups)
and `subtask-rows` (expanded subtasks) add their settings to it without a second store or a
second migration of the same kind. The plan shows how.

Each PR's question carries screenshots of a sectioned list sorted by due date, at desktop and
phone widths, light and dark. Groups and expanded subtasks join those screenshots in their own
cycles.

## Acceptance criteria (the contract)

"The list" is a project's list view (`/p/{id}`). "Columns" are the ones it shows today: the task
name, the assignee, the due date, and the project's custom fields.

- **R1** — The list SHALL offer as its sort exactly one of: manual; due date; title; assignee;
  owning team; start date; created; completed; or any one of the project's custom fields. Every
  key but manual SHALL take a direction, ascending or descending.
- **R2** — WHILE a key other than manual is on, the list SHALL order tasks by it ascending as
  follows, and in the reverse order descending: due date by date, then time, as My Tasks orders
  them; title, assignee, owning team, and person or team field values by the name shown, ignoring
  letter case; number fields numerically; date and date-and-time fields, start, created and
  completed chronologically; single selects in the field's option order; multi selects as
  Clarification Q6 settles.
- **R3** — WHILE a key other than manual is on, a task with no value for it SHALL come after every
  task that has one, ascending and descending alike.
- **R4** — WHILE a key other than manual is on, sections SHALL keep their own order, with the tasks
  in no section first, and the sort SHALL order the tasks within each, as Clarification Q2
  settles; no task SHALL be shown outside its section.
- **R5** — WHILE the sort is manual, the list SHALL show the dragged order it shows today, and the
  project's editors SHALL drag tasks as they do today.
- **R6** — WHILE a key other than manual is on, no task row SHALL show a grip or start a drag, at
  any width and for any viewer. Choosing manual again SHALL show the same order as before the
  sort was chosen: sorting never changes the stored dragged order. Dragging sections is
  unchanged.
- **R7** — WHILE the list is sorted by a key that is one of its columns, that column's header SHALL
  show an arrow pointing in the sort's direction, and no other header SHALL show one. WHEN a
  person clicks or taps a column's name in the header, the list SHALL sort by that column,
  ascending; WHEN they do so on the column already sorted, the direction SHALL reverse. This
  holds for every viewer, view-only included, and a project editor SHALL still reach each custom
  field's column menu.
- **R8** — The project header SHALL show every viewer, view-only included, a control beside the
  view-only pill (or where it would be) that names the current sort and its direction, and opens a
  chooser of every key in R1 and both directions. At phone width, where column headers are hidden,
  the control SHALL stay in the header as a target at least 44 px each way, and the header SHALL
  not scroll sideways.
- **R9** — WHEN a person changes the sort, by the control or a column header, the change SHALL
  apply only to that person's view of that project; it SHALL be kept on the server, so the same
  person sees it on their next load in any browser or device; every other person's list SHALL be
  unchanged; and it SHALL need no editing rights and write no activity row.
- **R10** — WHILE a person has their own sort for a project, the control SHALL offer "Reset to the
  project's view"; WHEN they choose it, their list SHALL show the project's default view and
  follow later changes to it. WHILE they have none, the reset SHALL not be shown.
- **R11** — WHERE the viewer is one of the project's editors (B19), the control SHALL let them make
  the current sort the project's default view; every person without their own sort SHALL see it on
  their next load; and the change SHALL write one activity row on the project (who, when, before
  and after). For anyone else that action SHALL not be rendered at all (no disabled control), and
  a request to make it SHALL be refused with 403 naming the rule.
- **R12** — A project made after this ships SHALL have due date, ascending, as its default view.
  Projects that exist before it ships SHALL start with the default Clarification Q1 settles.
- **R13** — WHEN `GET /api/v1/projects/{id}/tasks` or the MCP's `list_tasks` is given an optional
  sort (a key from R1 and a direction), it SHALL return the tasks in the order R2–R4 give. Without
  one, it SHALL return them in the order Clarification Q4 settles. IF the sort names an unknown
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

- **Q1** — [NEEDS CLARIFICATION: Does "due date by default" change every existing project's
  current manual order on upgrade?]
  - **A.** Yes. Every project, old and new, starts with due date ascending as its default view. No
    stored order is lost (R6), and an editor gets the old order back by making manual the
    project's view.
  - **B.** No. Projects that exist at upgrade keep manual as their default view, so nobody's list
    moves under them; projects made after it start at due date.
  - **Recommended: A.** It is what was asked for ("default is due date"), the dragged order
    survives untouched, and one editor action restores it per project. B leaves the current team
    on an order the request moved away from.
- **Q2** — [NEEDS CLARIFICATION: How does sort apply within sections, and what breaks ties?]
  Sections stay first in every option.
  - **A.** Each section, and the no-section tasks above them, is sorted on its own; tasks with
    equal values keep their dragged (manual) order among themselves.
  - **B.** As A, but ties fall back to the order tasks were created.
  - **Recommended: A.** The order a team dragged into stays meaningful inside a due date, and the
    result is stable from load to load.
- **Q3** — [NEEDS CLARIFICATION: Is a person's own view one whole override, or one per setting?]
  This decides how `section-groups` behaves when an editor later changes the project's group.
  - **A.** Per setting. A person's sort is theirs once they change it; any setting they haven't
    changed (the group, once it exists) follows the project's default. "Reset to the project's
    view" drops all of their own settings for that project.
  - **B.** Whole view. The first change a person makes copies the project's whole view, and from
    then on none of the project's later changes reach them until they reset.
  - **Recommended: A.** An editor who adds a group to the project's view reaches people who only
    ever changed their sort.
- **Q4** — [NEEDS CLARIFICATION: In what order do `/api/v1` and `list_tasks` return tasks when no
  sort is given?]
  - **A.** The order the key's owner sees in the list: their own sort if they have one, else the
    project's default. This keeps today's documented promise, "in list order".
  - **B.** Always the project's default view, whoever asks.
  - **C.** Always manual, as today, whatever the views say.
  - **Recommended: A.** An API key carries exactly its owner's rights and view, and the docs keep
    meaning what they say.
- **Q5** — [NEEDS CLARIFICATION: Under a sort, when a task's sorted value is edited in place, or a
  task is added, does its row move at once?]
  - **A.** No. The row stays where it is until the list next loads (a reload, a sort change, the
    completed toggle); a task added from a section's add row appears at that section's end until
    then.
  - **B.** Yes. The row moves to its sorted place as soon as the change is saved.
  - **Recommended: A.** A row doesn't jump out from under the pointer mid-edit, and it matches how
    rows redraw in place today.
- **Q6** — [NEEDS CLARIFICATION: How does a multi select sort, when a task can hold several
  options?]
  - **A.** By its earliest chosen option in the field's option order, then by the next, and so on.
  - **B.** Multi selects aren't offered as sort keys.
  - **Recommended: A.** The request says "any custom field (selects in option order)"; A is the
    nearest reading that is still stable.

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
