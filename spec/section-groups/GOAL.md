# GOAL — Groups inside sections, as collapsible swim lanes

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** section-groups
- **kind:** feature
- **appetite:** big · *a new axis through the list (rendering, add rows, drag, folding moved to
  the server, the per-person store, `/api/v1` and the MCP), across two human-gated paths.*

## Problem

A project's list has one level of structure: sections. A team that splits each section by who
does the work, which team owns it, or a stage or role field has no way to see that split. Today
they scan a long section, or invent more sections, which then duplicate a value the tasks
already carry in a field.

Folding is also thin. A section folds away, but the browser remembers it, so the phone and the
desktop disagree, and a cleared browser forgets.

## Outcome / vision

A project may add one group level inside each section, by the owning team, the assignee, or one
of its single-select, team or person columns. Each section then reads as a set of swim lanes:
a header per value drawn the way that value is drawn everywhere else (the option's or team's
colour pill, the person's avatar), with its count, folding away like a section does. "No value"
is the last lane. Sort (`list-sort`) still decides the order of tasks; grouping only splits them.

Adding a task in a lane gives it the lane's value, so the lane is a place to work in, not only
a view. Each person's grouping and folds follow them from the phone to the desktop, because the
server keeps them, in the same per-person view settings `list-sort` brings. "Reset to the
project's view" drops a person's own sort and group, as the directive says; folds are not part of
it and stay.

Today's rule (B19) lets anyone who may add a task to a project also set every groupable value on
it, since adding needs project-editor rights and those cover assigning and field values. So a
lane's add row is absent only where adding is. R6 still holds if that rule ever splits.

Scripts and agents see the same lanes: `/api/v1` and the MCP's `list_tasks` return tasks in the
grouped order with each task's group, so an agent's answer matches what a person sees.

## Acceptance criteria (the contract)

"The list" is a project's page at `/p/{id}`. "Groupable" means: the owning team, the assignee,
or a single-select, team or person field the project shows as a column. "The view's grouping"
is the person's own choice for the project, or else the project's default.

- **R1** — WHERE the view's grouping is set, the list SHALL split the top-level tasks of every
  section into groups by that key, one group per value present, each task under exactly one
  group. [NEEDS CLARIFICATION: Q4, whether the tasks in no section group too; Q2, whether empty
  groups show.]
- **R2** — The grouping choices the list offers SHALL be exactly "None", "Owning team",
  "Assignee", and each single-select, team and person column of the project, by name; a
  multi-select column or any other field type SHALL NOT be offered.
- **R3** — Each group SHALL have a header drawn like its value (a single-select option's or a
  team's colour pill with its name, a person's avatar with their name; "No value" for tasks
  without one) and the number of task rows it holds, shown while it is open and while folded.
- **R4** — Groups SHALL run in option order for a single-select, and by name for owning team,
  assignee, team and person; "No value" SHALL come last. Within a group, tasks SHALL be in the
  view's sort order (`list-sort`), and under the manual sort in their order within the section.
- **R5** — WHEN a person folds or unfolds a section or a group, the list SHALL show the same
  folds for that person on that project after a reload and in another browser signed in as
  them, and SHALL NOT change the folds anyone else sees. This includes people who may only view
  the project. [NEEDS CLARIFICATION: Q5, whether a fold covers one section's group or that value
  in every section.]
- **R6** — WHERE the view is grouped, a person who may add tasks to the project and may set the
  grouped value SHALL see an add-task row in each group; a task added there SHALL appear in that
  section and group with that value set (with none set under "No value"), and the task's
  history SHALL record the value. IF the person may not set the grouped value, THEN that group
  SHALL show no add-task row.
- **R7** — WHILE the view is grouped and sorted manually, a person who may reorder the
  project's tasks SHALL be able to drag a task within its group, and the new order SHALL hold
  after a reload; a drop that would change the task's grouped value SHALL NOT be possible.
  (Wording follows Q1's ruling.) [NEEDS CLARIFICATION: Q1]
- **R8** — The project header's view control (`list-sort`) SHALL name the grouping beside the
  sort ("Due date · Grouped by Workstream"; the sort alone when ungrouped) and SHALL let any
  person who can see the project set their own grouping, and a project editor set the project's
  default; "Reset to the project's view" SHALL return the person's grouping to the default.
- **R9** — IF the view's grouping names a field that is no longer a groupable column of the
  project, THEN the list SHALL render ungrouped, without an error, and the view control SHALL
  name no grouping.
- **R10** — `GET /api/v1/projects/{id}/tasks` and the MCP's `list_tasks` SHALL take an optional
  group with the same choices as R2, SHALL return the tasks in the order the list shows them
  under that grouping (section, then group, then the sort), and each task SHALL carry its group:
  the key and the value's id and name, or null for "No value". `docs/api.md` and `docs/mcp.md`
  SHALL say so. [NEEDS CLARIFICATION: Q3, what an omitted group means.]
- **R11** — IF a request's group names anything not groupable in that project (an unknown id, a
  field the project doesn't show, a multi-select), THEN `/api/v1` SHALL answer 400 with a message
  naming the problem, and the MCP SHALL return a tool error with the same words; the answer SHALL
  be the same whether or not that id exists elsewhere.
- **R12** — WHILE a person may only view the project, the grouped list SHALL show its group
  headers, counts and folding as for an editor, with no add-task row, no drag grip, and every
  cell in the view-only marks (B19); the view control SHALL still let them set their own grouping.
- **R13** — At phone width (375 px), each group's fold control SHALL be a target at least 44 px
  tall, the header's pill or avatar, name and count SHALL fit one line (a long name truncated),
  and the grouped list SHALL NOT scroll sideways.
- **R14** — Rendering a grouped list SHALL ask the editing rule no more often than rendering the
  same list ungrouped, by the measure `rights-before-render` sets.

## Non-goals (no-gos)

- **More than one group level**, or groups above sections. Sections stay the first level.
- **Grouping by a multi-select**, or by a date, number, text or checkbox field.
- **Grouping My Tasks** or any page other than a project's list.
- **Subtasks in groups.** Subtasks never split into groups; they stay under their parent
  (`subtask-rows`, whose subtask folds join the same per-person store).
- **Sort itself:** its keys, the store, the header control and the API's sort parameter are
  `list-sort`'s. This cycle adds grouping and folds to them.
- **Carrying over folds a browser kept before this cycle.** Sections open once after the change;
  each person folds them again and the server keeps it from then on.
- **Changing a value by dragging across groups,** unless Q1 rules option (A).
- **The team field type** itself (`team-field`) and the rights cache (`rights-before-render`).

## Clarifications

- **Q1 (open):** [NEEDS CLARIFICATION: how drag-to-reorder behaves across groups, under the
  manual sort (the only sort with drag).]
  - (A) A drop into another group sets the task's grouped value (and its section, across
    sections), where the dragger may set that value; elsewhere the row can't enter that group.
  - (B) **Recommended.** A task moves only among groups of its own value: within its group, or
    into the same value's group in another section (which moves its section, as dragging between
    sections does today). Changing the value goes through the cell or the task's detail. A drag
    never hides a second write, and no drop needs refusing after the fact.
  - (C) No drag while grouped; the grip hides as it does under a non-manual sort.
- **Q2 (open):** [NEEDS CLARIFICATION: which groups appear in a section.]
  - (A) **Recommended.** Only groups that hold at least one task in that section; a section with
    no tasks shows one add-task row with nothing pre-filled. Short on the phone, and the same rule
    for every key.
  - (B) As (A), but a single-select grouping shows every option, empty ones too, so each option
    has an add row.
- **Q3 (open):** [NEEDS CLARIFICATION: what `/api/v1` and `list_tasks` do when no group is given.]
  - (A) **Recommended.** The caller's view grouping (their own, else the project's default), so
    "in the order the list shows them" stays true; an explicit "none" asks for no grouping. Rule
    the same way as `list-sort` rules for an omitted sort.
  - (B) Ungrouped unless asked, so existing scripts see no change in order.
- **Q4 (open):** [NEEDS CLARIFICATION: whether the tasks in no section, above the first one,
  group too.]
  - (A) **Recommended.** Yes, the same way, so a project with no sections can still use lanes.
  - (B) No; they stay one flat block.
- **Q5 (open):** [NEEDS CLARIFICATION: what folding a group covers.]
  - (A) **Recommended.** That group in that section only; the same value in other sections stays
    as it was. A lane belongs to its section.
  - (B) That value's group in every section of the project.

## Related materials

- Seed: [`issues/section-groups.md`](../../issues/section-groups.md), filed at shaping.
- Source: the maintainer's list-view request of 2026-12-01, item 3, with its "where sort and
  group live" and "for every cycle" paragraphs.
- Design: `spec/spike-0.1.0/DESIGN.md` B11 (custom fields), B18 (every width), B19 (scoped
  editing); `AGENTS.md` § Invariants 1, 2, 3, 7 and 8.
- Anchors on `main` (63cb502):
  - the list's route and context: `src/cairn/web/routes/projects.py` (`project_view`,
    `list_context`);
  - templates: `src/cairn/web/templates/projects/list.html`,
    `src/cairn/web/templates/components/section.html` (today's fold toggle and add-task row),
    `components/task_row.html`, `components/person_chip.html`, `components/team_field.html`;
  - script: `src/cairn/web/static/js/cairn.js` (folds kept in `localStorage` under
    `cairn:folded`; task drag with one `tasks` Sortable group across sections);
  - API and MCP: `src/cairn/web/api/read.py` (`project_tasks`, `tasks_of_project`),
    `src/cairn/web/mcp.py` (`list_tasks`), `docs/api.md`, `docs/mcp.md`;
  - rules: `src/cairn/db/editing.py` (`PROJECT` to add, `ASSIGN` for assignee and owning team,
    `TASK` for field values), `src/cairn/db/fields.py` (`TYPES`).
- Depends on, in landing order:
  - `rights-before-render` (cycle 3): assumed to settle, once per page, whether the viewer may
    add tasks, assign, and set field values in this project, readable by templates without a
    query, and to state the measure R14 uses.
  - `team-field` (cycle 4): assumed to add a `team` field type whose value is one team, drawn as
    that team's colour pill, editable under `TASK` like every field. Grouping by it needs it.
  - `list-sort` (cycle 5): assumed to bring the per-person, per-project view settings kept on
    the server, the project's default view set by its editors, "Reset to the project's view",
    the header control beside the view-only pill, the manual sort as the only sort with drag,
    and the API's and MCP's sort parameter. This cycle adds the grouping and the folds to that
    store and that control.
- Neighbour: `subtask-rows` (cycle 7) keeps subtasks under their parent and stores subtask folds
  in the same per-person store.
- Each PR's `question` carries screenshots of a sectioned, grouped, sorted list at desktop and
  phone widths, light and dark (the request's "for every cycle"); the expanded task in those
  screenshots waits for `subtask-rows`, which lands after this cycle.
