# PLAN — Groups inside sections, as collapsible swim lanes

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

A person picks a grouping in the list's view control (none, owning team, assignee, or one of the
project's single-select, person or team columns), and each section splits into lanes, one per
value present, "No value" last. One new module, `cairn.db.grouping`, turns a stored or requested
grouping into lanes, after `list-sort`'s order, so the page, `/api/v1` and the MCP's `list_tasks`
show the same order. The grouping, and every fold of a section or a lane, live in `list-sort`'s
per-person view store as three new keys: **no migration**. Folds move from the browser to the
server and draw folded on every load. A lane's add row pre-fills its value, logged in the task's
history; dragging stays inside lanes of one value. Four phases: the model and the API pair; the
grouped page; folds and drag; the browser smoke.

## 2. Design

This builds on the tree after the queue lands: `list-sort` (`cairn.db.views`, `cairn.db.ordering`,
the view control, `routes/views.py`), `rights-before-render` (`http.settle`) and `team-field`
(the `team` field type). Names from those cycles are their plans' names; the build reads what
landed (§ 5, queue drift).

### What people see

- **The view control** (`list-sort`'s button beside the pills) names the grouping after the sort:
  "Due date ↑ · Grouped by Stage", "Manual order · Grouped by owning team", or the sort alone
  when ungrouped (R8). Its menu gains a **Group by** block, for every viewer: None, Owning team,
  Assignee, then each single-select, person and team column by name, in column order, the
  current one marked (R2). Picking one keeps it as the person's own grouping. "Make this the
  project's view" (editors only) now makes both the sort and the grouping the default. "Reset to
  the project's view" shows while the person has their own sort or grouping and drops both;
  folds stay (R8).
- **Lanes.** While grouped, each section, and the tasks in no section (Q4), shows one lane per
  value that has a task there, in option order for a single select and by name otherwise, "No
  value" last (R1, R4, Q2). A lane's header is one full-width button: a chevron, the value drawn
  as it is everywhere (an option's or team's colour pill, a person's avatar and name, or "No
  value"), and the number of rows in it, shown open or folded (R3). Within a lane, rows follow the
  sort, or, under the manual order, their order in the section (R4). Subtasks stay under their
  parents as today.
- **Folding.** A section or a lane folds with one tap, for anyone who can see the project. The
  server keeps each person's folds, so a reload, another browser or the phone shows them; nobody
  else's change (R5). Folding a lane folds that lane in that section only (Q5). Folds a browser
  kept before this change are not carried over: sections open once.
- **Adding in a lane.** For someone who may add tasks, each lane has its own add row ("Add
  task…"), and a task added there lands in that lane with the value set, and its history says so
  (R6). The "No value" lane's add row sets nothing. A section with no tasks shows one plain add
  row (Q2). A lane whose value no one can set any more (an archived option, a disabled person)
  has no add row.
- **Dragging** (manual order only, editors only): a row drags within its lane, or into the lane of
  the same value in another section, which moves it there; a lane of another value never accepts
  it (R7, Q1). An empty section still accepts a drop.
- **View-only people** see lanes, counts and folding, with no add rows, no grips and the view-only
  marks on every cell (R12).
- **At phone width** the lane header is at least 44 px tall, one line, its name truncated, and
  the list never scrolls sideways (R13).
- **A stale grouping** (a field removed from the project, or no longer a single select, person or
  team field) never errors. A person's own stale grouping falls back to the project's default
  grouping; if that is stale too, or there is none, the list shows ungrouped and the control
  names no grouping (R9).

### The database: no migration

`list-sort`'s `008_view_settings.sql` adds `view_default` and `view_personal`, one row per
setting with a JSON value, keys checked only for their form ([list-sort PLAN § Extension]). This
cycle adds three keys in Python, as that extension says, and no schema change:

| Key | Kind | Value | Reset drops it |
|---|---|---|---|
| `group` | view key (joins `VIEW_KEYS`) | `"none"`, `"team"`, `"assignee"` or `"field:<id>"` | yes |
| `section_folds` | list state, personal only | JSON array of section ids | no |
| `group_folds` | list state, personal only | JSON array of `"<section id or none>/<key>/<value id or none>"` | no |

- No `group` row means ungrouped; a person's `"none"` overrides a grouped default. The default's
  "ungrouped" is no row (`set_default(…, unset="none")`), as manual is for sort.
- A fold entry names one lane in one section (Q5); folds made under another grouping just don't
  match. Entries that match nothing drawn are ignored.
- **Bounded.** Each fold write drops entries whose section is no longer in the project.
  **Section ids are reused** (SQLite reuses the highest `INTEGER PRIMARY KEY` after a delete,
  probed), so deleting a section also strips its id from every person's two fold keys for that
  project, in the delete's own write, one statement ([03 § 2](research/03-folds-and-drag.md)).
  Otherwise a new section could appear folded for someone who folded the old one.
- A gate checks that nothing under `src/cairn/db/migrations/` changes on this branch. If the
  build finds a migration is needed after all (`list-sort` landed a different store), it stops
  and asks; it would be `009`.

### The model: `src/cairn/db/grouping.py` (new)

Plain Python over rows already read, beside `list-sort`'s `ordering`, connection first where it
reads.

- `fields.GROUPABLE = ("single_select", "person", "team")`, in `cairn.db.fields` beside `PICKED`.
- `Group(key, field)`, `Group.NONE`, `str(group)` the canonical key, `group.grouped`.
- `choices(columns) -> list[(key, label)]`: "None", "Owning team", "Assignee", then each column
  of a groupable type by name, in column order; two columns of one name are told apart as
  `shape.field_map` does (R2).
- `parse(text, columns) -> Group`: exactly `none`, `team`, `assignee` or `field:` + ASCII digits
  (a regex, not `isdigit`) naming a groupable column of this project; anything else raises
  `tasks.Invalid('group: "<as sent>" isn\'t one of this list\'s groupings.')`. The set is built
  only from the live columns, so an unknown id, another project's field, a private project's
  field, an archived field, a multi select or an empty string read the same (R11, § Invariants 1).
- `resolve(stored, columns) -> Group | None`: a stored value that no longer parses is `None`
  (stale), with no error and no write; the row stays, so re-adding the column brings the grouping
  back (R9).
- `current(conn, project_id, user_id, columns) -> (Group, own)`: the one helper the page and the
  API use. **The person's own grouping if it resolves, else the project's default if it
  resolves, else none** (R9 as ruled at plan sign-off, the same fallback as `ordering.current`'s
  for a stale sort). A person's own `"none"` resolves, so it still overrides a grouped default.
  `own` says whether the person has a `group` row, stale or not, so "Reset" shows while one is
  there.
- `Lane(key, value_id, label, look, rows)`: `value_id` and `label` are `None` for "No value";
  `look` is what the header draws (option colour, team colour, a person's display name and
  colour).
- `split(group, rows, values, places) -> list[Lane]`: buckets rows already in order by their
  value, stably, and returns only lanes with rows, ordered by place: an option's index in the
  field's options with archived ones included (one `fields.options(…, archived=True)` read, only
  for a single select); `(name.casefold(), id)` for owning team, assignee, person and team
  columns; "No value" last (R4). Lane identity is the id, never the name, so two teams with one
  name are two lanes.
- **Each task's value comes from what the list already reads** (R14, [01 § 2](research/01-grouping-and-api.md)):
  owning team and assignee from the row (`team_id`, `team_name`, `team_colour`, `assignee_id`,
  `assignee_name`, `assignee_colour`); a field from `fields.values_of` (`Value.option`,
  `Value.person`, and `team-field`'s team value with its id, name and colour).
- **Order everywhere** (R4, R10): rows are ordered flat by the view's sort
  (`ordering.ordered`), bucketed by section as today, then each section is split. Every step is
  stable, so under the manual order each lane keeps the section's order.

### The list page (`routes/projects.py`, templates, CSS)

- `list_context` reads the grouping with `grouping.current` and the person's folds from the same
  `views.effective` read, then gives each section (and the loose block) `lanes`: `None` when
  ungrouped, else the split, each lane carrying its fold token and whether it is folded, and
  whether its value can be set (below). The context's `groups`, which means sections today, is
  renamed `sections` (in `list_context`, `list.html`, `section.html` and the `settle` line), so
  "group" means only this cycle's level. It adds `grouping`, `group_own`, the chooser entries,
  `section_folds`, and the label for the control. All of it in the handler; templates read
  nothing new.
- **`components/section.html`** renders today's body unchanged when `lanes` is `None`, so the
  ungrouped HTML and rights-before-render's goldens hold for sections and rows. While grouped,
  the body holds one `.lane` per lane: an `h3.lane__head` holding `button.lane__toggle`
  (`data-collapse`, `aria-expanded`, `aria-controls`), a new `components/lane_value.html` (the
  option or team pill as `field_value.html` draws one, `person_chip.html` with no actions, or "No
  value"), and `.lane__count`; then `.lane__body` (`id="body-<sid|loose>-<value id|none>"`, which
  the toggle's `aria-controls` names) with its `.rows` (`id="rows-<sid|loose>-<value id|none>"`,
  `data-section`, `data-lane="<key>:<value id|none>"` on every page, and `data-sortable-tasks`
  only where it is today: editors, manual order) and its add row. `data-lane` only names a
  lane; a Sortable is made only on `[data-sortable-tasks]`, as today. A grouped section with no
  tasks has no lanes and shows the plain add row (Q2). `team_field.html` (the pane's owning-team
  select) is not reused, and the lane header carries no `hx-*` attribute for anyone: the value is
  drawn, never a picker.
  **One rows loop.** Grouped or not, `section.html` draws its rows through a single
  `{% for task in rows %}…{% endfor %}` whose body is one include, written once: the body loops
  over `lanes`, or over one stand-in with no header when ungrouped, and the lane's header, body
  wrapper and add row are drawn only for a real lane. `subtask-rows` turns that one body into
  `components/task_branch.html` (amendment below).
- **Folded on the server.** `section.html` draws `is-folded` and `aria-expanded="false"` from
  `section_folds`; a lane from its own flag. A direct load and an htmx swap both show the stored
  state (§ Invariants 8), with no flash.
- **The add row in a lane** posts the title, `section`, and hidden `group` (the grouping's key)
  and `value` (the id), with `hx-target` its lane's `.rows`. The "No value" lane and the
  ungrouped form post no `group`, so today's form is byte-identical. Every lane has one, the loose
  block's lanes included, since R6 says each group; ungrouped, the loose block keeps today's rule
  (an add row only while the project has no sections). Its `aria-label` names the section and the
  value; after a new section is made, only the first add row in it carries `autofocus`.
- **Who sees it** (R6, R14). A lane's add row shows when the page's settled `project` answer
  (`may_change`, the one `can_edit(project.id, "project")` `list.html` already reads) is true and
  the value can still be set by anyone (not an archived option, not a disabled person; known from
  the options read and the values already on the page). Under B19 a project editor of P may
  `ASSIGN` and `TASK` on a task whose only home is P, which is every task the add row makes; a
  test in `tests/test_editing.py`, beside the rule's own tests, pins that equivalence for every
  person in a matrix, so a change that splits the rule fails there before any page can offer an
  add row the route would refuse (deviation row 1). No new `can_edit` target, no read during
  render; `rights-before-render`'s extension point says the group add rows read the page's
  project answer. (The GOAL assumed that cycle would also settle "may assign" and "may set field
  values" per project; as built, `settle` answers `task`, `project` and `field` only. § 5.)
- **`add_task`** (`routes/tasks.py`) takes `group` and `value`. Before the write: parse `group`
  against the project's columns with `grouping.parse` (a 400 with R11's sentence). An empty
  `value` sets nothing. Inside the one write, after `tasks.create` and `created()`:
  - `assignee` or `team`: `require_changes(conn, me, task_id, {"assignee_id" | "team_id": value})`
    on the writer (it asks `ASSIGN` with its own words), then `activity.task_edits(…,
    tasks.update(…))`, as `api/write.py`'s task creation already does;
  - `field:<id>`: `editing.require(conn, me, task_id, Action.TASK, …)` on the writer, then
    `fields.set_value` and the `field:<id>` activity row as `routes/fields.py` logs a value.
  A refusal (403) or `tasks.Invalid` (400, a disabled person, a missing team, an archived or
  foreign option) raises inside `db.write()`, which rolls back, so no task is left behind. The
  answer stays `task_row.html` (`fresh=True`).
- **Rows stay put until the list redraws** (`list-sort`'s Q5): editing a row's grouped value from
  its cell or the pane redraws the row in place; the list moves it on the next load. No swap
  targets a lane, and each task is in one lane, so `#task-N` stays unique.
- **The view control** (`components/view_control.html`): the label, the Group by block (each item
  `hx-post`s `{"group": …}` to `/p/{id}/view`, inside `list-sort`'s anchored `edit_controls`
  exemption), "Reset" while `View.own` holds `sort` or `group`. The marked choice and the label follow
  `grouping.current`: a stale own grouping shows the default's, and "None" when nothing resolves.
- **Routes** (`routes/views.py`, all `project_or_404` first):
  - `POST /p/{id}/view` takes `group` beside `sort` (either or both); parsed, then
    `views.set_own(…, "group", str(group))`. No right, no activity (R8).
  - `POST /p/{id}/view/reset` drops `VIEW_KEYS`, now `("sort", "group")`.
  - `POST /p/{id}/view/default` takes `group` beside `sort`; both parsed before the write; in the
    write, `views.set_default(…, "group", …, unset="none")`, one `activity.project(…, "group",
    before, after)` row when it changed, and the editor's own `group` dropped with their `sort`
    (as `list-sort`'s deviation row 4).
  - `POST /p/{id}/view/fold` (new): `section` (an id of this project, or empty for the loose
    block), optional `lane` (`<key>/<value>`: the key parsed against the project's groupable
    choices, the value `none` or ASCII digits, anything else a 400), `folded=1|0`. A section not
    in this project is a 404, as any id in a request; an empty section with no lane is a 400. In
    one `db.write()`, `views.mark` sets or unsets that one entry, reading the person's row on the
    write connection, so two tabs can't lose each other's folds. 204. Visibility only, no
    activity: it joins the route walk's allow-list as "your own view of a project".
- **`views.mark(conn, project_id, user_id, key, entry, on, *, prune, cap=None)`** is the shared
  list-state helper (`subtask-rows`' `expanded` uses it too). Inside the write it reads the row,
  adds or removes the entry, runs the key's own `prune(conn, entries) -> entries` **on the
  writer**, keeps at most `cap` entries when a cap is given (oldest dropped), and upserts, or
  deletes the row when it is empty. The fold keys pass `prune=views.live_sections(project_id)`,
  which drops every entry whose section is gone (so a fold racing a delete can't keep the deleted
  id), and `cap=views.FOLD_CAP` (500); `expanded` passes its own prune and no cap (amendment
  below). Section
  ids are stored as integers in `section_folds` and as the decimal text before the first `/` in
  `group_folds`. `views.forget_section(conn, project_id, section_id)` is the delete's one
  statement, matching an integer exactly and a lane entry by its whole prefix up to `/` (so 9
  never strips 19 or 91); `delete_section` calls it in its write.
- **`static/js/cairn.js`**:
  - the fold handler takes `toggle.closest(".lane, .section")`, flips it at once, then posts
    `/p/<id>/view/fold` with `htmx.ajax` from `document.body` (never the toggle: htmx sends
    nothing for a source that has left the page, which a redraw of `#view` would cause; CSRF
    from the body's headers), `swap: "none"`, each post chained after the previous one so quick
    taps land in order. While a fold post is pending, a request that redraws `#view` (the view
    control, Show completed, a section's delete) waits for it: an `htmx:confirm` listener holds
    it and issues it when the chain settles, so the redraw reads the stored fold. The toggle has
    no `hx-post`, so view-only pages carry no edit control;
  - the `cairn:folded` storage and the `onLoad` re-apply go; one guarded
    `localStorage.removeItem("cairn:folded")`;
  - quick-add and `n` focus the first visible add row, as today; under grouping that is a lane's
    row, whose header just above it names the value it will set, and its `aria-label` says so
    too. Opening a folded lane, and its folded section, to reach it posts each unfold;
  - `sortables()` (still only on `[data-sortable-tasks]`): a `.rows` with `data-lane` gets the
    Sortable group `tasks:<data-lane>`, so it accepts only rows of the same value; an empty
    grouped section's `.rows` (marked `data-lane-any`) is the only one whose group has a `put`
    function, accepting any name that starts `tasks:`; ungrouped lists keep `"tasks"`. Drops post
    `/t/<id>/move` with lane neighbours, unchanged: a position between two lane neighbours keeps
    the lane's order whatever other lanes hold ([03 § 4](research/03-folds-and-drag.md)). After
    a drop into a lane-less section, the list redraws (`GET` of its own URL into `#view`), so the
    row gets its lane and nothing else can follow it in;
  - on every `htmx:afterSwap` inside `#view`, and after a drop, `recount` sets each lane's count
    from its rows and hides a lane that has none (R1: a lane shows only while it holds a task).
    It counts a lane's direct row-like children with one selector, `ROW_ITEMS = ":scope >
    .task-row, :scope > .task-branch"`, named once in `cairn.js`: `.task-row` is a row today and
    `.task-branch` is `subtask-rows`' wrapper around a top-level row and its open subtasks, so a
    subtask row is never counted and an expanded row still counts once (amendment below);
  - the add-row selectors (`n`, quick-add) take `.add-task:not([data-add-subtask])`, so a
    subtask's add row is never the one they focus.
- **CSS** (`static/css/cairn.css`), the approved subheads design below, written with the
  stylesheet's own tokens so dark mode follows with no rule of its own:
  - `.lane { margin-top: var(--s2) }`; `.lane__head { margin: 0; font: inherit }` (the `h3`
    adds no size or spacing of its own);
  - `.lane__toggle { display: flex; align-items: center; gap: var(--s2); width: 100%;
    min-width: 0; min-height: 34px; margin: 0; padding: 4px 8px 4px 20px; border: 0;
    border-bottom: 1px solid var(--hairline); border-radius: 0; background: none;
    color: var(--ink); font: inherit; text-align: left; white-space: nowrap }`, with no hover
    fill or rounding;
  - `.lane__chev { flex: none; width: 12px; height: 12px; color: var(--ink-3) }` and
    `.lane.is-folded .lane__chev { transform: rotate(-90deg) }`;
  - `.lane__value { display: flex; min-width: 0; overflow: hidden }`; its pill
    `{ font-size: 13px; padding: 2px 10px; max-width: 100%; overflow: hidden; text-overflow:
    ellipsis }` (the codebase's `inline-block` fallback where `inline-flex` won't ellipsize); the
    "No value" pill `.pill--none { background: transparent; box-shadow: inset 0 0 0 1px
    var(--hairline); color: var(--ink-2) }`; a person's chip at its usual size;
  - `.lane__count { flex: none; font-size: 12px; color: var(--ink-3); font-variant-numeric:
    tabular-nums }`;
  - `.lane.is-folded .lane__body { display: none }`; rows inside a lane keep the list's grid and
    margins (no indent), and the lane's add row is today's `.add-task`;
  - under `(pointer: coarse), (max-width: 719.98px)`: `.lane__toggle { min-height: 44px;
    padding-left: 12px }` and the lane's pill `max-width: 240px` (R13).

  `assets.VERSION` hashes `static/`, so nothing is bumped by hand.

#### Visual design (approved 2026-12-01)

The maintainer compared three mockups of the grouped list, each built from Cairn's own tokens,
and picked option A, **subheads**. The mockup is kept outside the repo; the rules above are its
lane rules, and the build matches them.

- **Header.** Each lane header is one full-width button, inset one step from the section
  (`padding-left: 20px`), with a hairline under it and no rounded hover. It holds a 12 px chevron
  in `--ink-3`, the value's pill at 13 px with `2px 10px` padding, and the count at 12 px in
  `--ink-3` with tabular numerals.
- **Size.** `min-height: 34px` on desktop, 44 px on the phone (where the inset is 12 px and a
  pill is at most 240 px wide).
- **Spacing.** `var(--s2)` above each lane.
- **Rows.** Not indented: they keep the section's grid, and the lane's add row sits under them as
  today's add row does.
- **No value.** An outlined pill: transparent fill, a hairline ring, `--ink-2` text.
- **Folded.** The chevron turns −90°.
- **Dark.** The same rules, through the tokens.
- **Not taken:** option B, tinted bands (the header filled with the value's colour), and option C,
  indented lanes (the lane and its rows set in from the section).
- The mockup also draws a count beside each section's name. **Ruled out (2026-12-01):** the
  maintainer chose to leave it out, so the section header stays as it is today and only lanes
  carry a count.

### `/api/v1` and the MCP (R10, R11; § Invariants 7)

- `tasks_of_project(conn, me, project_id, *, completed=False, sort=None, group=None)`
  (`web/api/read.py`): after `project_or_404` and the sort, a given `group` is parsed (400 on the
  API, the same words as a tool error on the MCP, both from `tasks.Invalid`) and used for that
  answer only, never stored; no `group` is the caller's view grouping through `grouping.current`
  (Q3); `"none"` is ungrouped. Rows are ordered by section rank, then lane, then the sort.
- Each task then carries `group`: `{"key": "field:7", "id": 3, "name": "Review"}` (the option's
  label, the team's name, or the person's display name), or `null` for "No value". An ungrouped
  answer, and every other read (`my_tasks`, `get_task`), has no `group` member, so their JSON is
  unchanged and an agent can tell "ungrouped" from "No value". `schemas.Group` and an optional
  `Task.group` (msgspec `UNSET`, as `email` already is), filled through `shape.task_list`.
- `project_tasks` gains `group: FromQuery[str | None] = None`; `list_tasks` (`web/mcp.py`) gains
  `group: Annotated[str | None, Field(description=…)] = None`, its docstring one sentence, and
  passes it on; still `read_only=True`. Nothing else in `mcp.py`: `INSTRUCTIONS`, the aliases
  and the other tools are `mcp-field-tools`' and `list-sort`'s.
- Docs, same commit: `docs/api.md` (the `GET /projects/{id}/tasks` row and a paragraph after the
  sort's: the forms, the default, the order, the `group` member, the 400); `docs/mcp.md` (the
  `list_tasks` row, pointing to `docs/api.md`); `docs/architecture.md`'s map gains `grouping.py`.

### What this cycle needs from the earlier ones

- **`list-sort`**: `views.effective`, `set_own`, `drop_own`, `reset`, `set_default`,
  `VIEW_KEYS`; `ordering.current` and `ordering.ordered`; the control partial and
  `routes/views.py`; `tasks_of_project`'s `sort`. All per its PLAN.
- **`rights-before-render`**: `http.settle(request, tasks=…, project=…, fields=…)` in
  `project_page`, with the `project` answer settled; its `statements` spy in
  `tests/test_row_rights.py` for R14; its goldens, rewritten on purpose where the control's menu
  changes.
- **`team-field`** (its PLAN was not committed when this was written): the type name `team`;
  `fields.values_of` returning each team value's id, name and colour in its set read (its R9);
  `fields.set_value` taking a team id under `Action.TASK` (its R4, R7); a team value drawn as the
  team's pill. If its value attribute differs from `Value.team`, `grouping` and `lane_value.html`
  follow what landed.

### Amendment (2026-12-01): contracts shared with `subtask-rows`

`subtask-rows`' PLAN, signed off and committed at `bc4ea71`, builds on three pieces of this
cycle's code. They are settled here so it can build on this code unchanged:

- **`recount`** counts `ROW_ITEMS` (`:scope > .task-row, :scope > .task-branch`), not only
  `.task-row`. A selector list over the two classes, not a new shared class, so the row's
  markup, and every row golden, stays as it is. Without it, the first expand would hide every
  lane.
- **`views.mark(…, *, prune, cap=None)`** takes its prune rule and its cap per key. The fold
  keys keep the live-section prune and the 500 cap; `expanded` passes its own prune (ids that are
  live tasks homed in the project) and no cap, so a live open row is never dropped to a cap.
- **One rows loop** in `components/section.html`, shared by the grouped and ungrouped paths, is
  the one place `subtask-rows` changes to include `components/task_branch.html`. Its other
  assumptions hold as designed: Sortable's items are a lane's direct children and a drop reads
  `event.item.dataset.taskId` and the lane from `event.to`; a lane's add row answers through one
  partial (`task_row.html`, which it points at the branch); `n` and quick-add skip
  `.add-task[data-add-subtask]`.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `grouping.split` per section and for the loose block; only lanes with rows; each top-level row in exactly one lane |
| R2 | `grouping.choices` and `fields.GROUPABLE`; the control's Group by block; `parse` accepts exactly those |
| R3 | `lane_value.html` (pill, avatar, "No value") and `.lane__count` in the header, drawn folded or not |
| R4 | `split`'s place (option index with archived; casefold name, id; "No value" last) after `ordering.ordered`, all stable |
| R5 | `section_folds` and `group_folds` in `view_personal`; `POST /p/{id}/view/fold` (visibility only); folds drawn by the server; lane entries keyed by section |
| R6 | the lane add row (`group`, `value`); `add_task` parses before and asks `ASSIGN`/`TASK` on the new task inside the write, logs the value; the B19 equivalence pin; plain add row in an empty section |
| R7 | Sortable group `tasks:<key>:<value>` per lane; lane neighbours to `/t/<id>/move`, unchanged; no lane Sortable while sorted (`list-sort`) |
| R8 | the control's label and Group by block; `/view` and `/view/default` take `group`; reset drops `group` with `sort`, never folds |
| R9 | `grouping.resolve` → `None` for a stale value, no error, row kept; `current` falls a stale own grouping back to the default, and a stale default to none; the control names no grouping when none results |
| R10 | `group` on `project_tasks` and `list_tasks`; default `grouping.current`; `"none"`; the per-task `group` member; docs |
| R11 | `grouping.parse`'s one `tasks.Invalid` sentence from the request and the live columns; 400 and tool error |
| R12 | lanes, counts and fold toggles for every viewer; add rows and grips only under `may_change`; cells as rights-before-render settles them |
| R13 | `.lane__toggle` 44 px full width under coarse pointers and narrow screens; one truncating line; no sideways scroll |
| R14 | lanes draw from rows and values; add rows read the settled `project` answer; no new `can_edit` target |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against `AGENTS.md` § Invariants before research and again against this design.

- **§ 1 Visibility** — every view route and the API's group go through `project_or_404` first,
  so an unseen project is a 404 whatever the body. The fold route's `section` is checked against
  the project (404 for anyone else's); its lane value is never looked up, only matched against
  the person's own list, so it reveals nothing. The group refusal is built from the request and
  the project's own columns, so it never says whether a field exists elsewhere (R11).
- **§ 2 Editing and the activity log** — the project's default grouping is a project change:
  `editing.require(…, PROJECT, …)` and one activity row, as `list-sort`'s sort. A person's own
  grouping and folds need only visibility and write no activity; the fold route joins the walk's
  allow-list with that reason. A task added in a lane asks `ASSIGN` or `TASK` on the new task
  before its value is written, and writes the value's activity row, in the same transaction as
  the creation. Templates draw add rows only from the rule's settled `project` answer; the B19
  equivalence they rely on is pinned by a test (deviation row 1). § Invariants 2's personal-view
  bullet (added by `list-sort`) gains folds.
- **§ 3 The database** — no migration; new keys in existing tables. Every write is inside
  `db.write()`; the fold's read-modify-write reads on the writer, so it is atomic. Nothing slow
  inside a write (parsing happens before).
- **§ 7 The MCP** — `list_tasks` gains one argument and stays a thin, read-only call to
  `tasks_of_project` as the key's owner.
- **§ 8 The interface** — a direct load and a swap draw the stored grouping and folds (no
  client-only state left); one set of templates; 44 px lane targets; nothing only by hover (the
  fold is a tap, the chooser is in the control). No new vendored file.
- **§ 9 Tests** — per-test data directories, made-up people at `example.org`, the new smoke step
  on 127.0.0.1:8795 with its own data directory.
- **§ Conventions** — `grouping.py` joins `docs/architecture.md`'s map in its commit; the API and
  MCP docs change with the parameter; README's list paragraph names grouping and folding in the
  commit that draws them; no R/P ids in source.
- High-blast-radius paths touched: `src/cairn/web/mcp.py` (one tool's signature). `editing.py`,
  `visibility.py`, `http.py` and `migrations/` are not changed.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. A lane's add row reads the page's settled `project` answer, combined in Python with whether anyone can still set the value; it does not ask the rule a "may set this on a new task" question. A test in `tests/test_editing.py` pins B19's equivalence (for every person in a matrix, `can_edit(P, PROJECT)` equals `can_edit(t, ASSIGN)` and `can_edit(t, TASK)` for a task just made in P), and the route asks `ASSIGN`/`TASK` on the new task inside its write. | R6 says the add row shows only where the person may set the value, and the Outcome says that must hold if B19 ever splits; R14 forbids per-lane asks; rights-before-render's `settle` answers `task`, `project` and `field` only, not "may assign" per project as the GOAL assumed. | A new function in `editing.py` (a human-gated path) for a question whose answer today is exactly the project answer; the pin makes a split fail beside the rule instead, and the in-write ask refuses a write even then. Accepting the pin as "still holds" is a sign-off item (§ 5). |
| 2. A lane whose value no one can set (an archived option, a disabled person) shows no add row. | Its value can't be written: `fields.set_value` and `tasks.clean` refuse it for everyone, so "may set the grouped value" (R6) is false for every person. | Showing an add row that always fails would put a control on the page that the route refuses (§ Invariants 2). |
| 3. While grouped, a section with no tasks accepts a dropped row of any value, and the list then redraws so the row sits in its lane. | It has no lanes (Q2), so per-value Sortable groups would make it unreachable by drag; the drop moves the section only, never the value (Q1 B). | Refusing it would remove today's way to move a task into an empty section whenever the list is grouped. A non-empty section that lacks the value's lane stays unreachable by drag, as R7 implies. |

Each row read against the R-IDs it touches: row 1 shows the add row exactly where R6 says while
B19 holds, and fails a test the moment it doesn't; R14 holds with no new ask. Row 2 reads "may set"
as "may set it now", for everyone alike; R6's "each group" still holds for every settable value.
Row 3 drops into no group, so R7's "a drop into a group of another value" stays impossible.

## 4. Rabbit holes (resolved)

- **The store and the migration** → three keys in `list-sort`'s tables, as its extension says; no
  `009`; a gate checks the migrations folder is untouched ([04 § 2](research/04-tests-and-smoke.md)).
- **Where each task's value comes from, at no cost per row** → the rows and `values_of` already
  carry names and colours; one options read for a single select ([01 § 2](research/01-grouping-and-api.md)).
- **Ordering inside lanes** → stable passes: sort, section, lane ([01 § 3](research/01-grouping-and-api.md)).
- **A stale own grouping** → falls back to the project's default, then to none, as `list-sort`
  does for a stale sort (R9 as ruled at plan sign-off; [00](research/00-digest.md)).
- **"May set" without a per-lane ask** → the project answer plus a pinned B19 equivalence
  (deviation row 1; [02 § 8](research/02-list-and-add-rows.md)).
- **Folds and concurrency** → set or unset one entry, read on the writer inside the write
  ([03 § 2](research/03-folds-and-drag.md)).
- **Section ids reused after a delete** → probed; the delete strips the id from everyone's folds
  ([03 § 2](research/03-folds-and-drag.md)).
- **Restricting drops to one value** → SortableJS 1.15.7's string groups accept only the same
  name; lane neighbours keep lane order in `tasks.move` (20,000 simulated drops)
  ([03 § 4](research/03-folds-and-drag.md)).
- **View-only pages counting the new controls as edits** → fold toggles post from the script, no
  `hx-post`; lanes carry `data-lane`, never a `data-sortable…` name
  ([02 § 6](research/02-list-and-add-rows.md), [03 § 3](research/03-folds-and-drag.md)).
- **R14's measure** → rights-before-render's `statements` spy, equal rights counts grouped and
  ungrouped, flat totals as lanes multiply ([04 § 3](research/04-tests-and-smoke.md)).
- **Adversarial review** (one fresh reviewer over the GOAL and this design, research withheld,
  hunting tests that pass while the feature is broken). It found 3 HIGH, 6 MEDIUM and 9 LOW; all
  are folded:
  - HIGH: a fold posted from its toggle is silently dropped by htmx when a redraw removes the
    toggle first → folds post from `document.body`, and redraws of `#view` wait for pending fold
    posts; a smoke check folds, changes the grouping at once and reloads;
  - HIGH: R7's "SHALL NOT be possible" had no negative test → the smoke drags onto another
    value's lane (same and other section) and onto a non-empty section without the value's lane,
    and asserts no move request and the row back in place; only `data-lane-any` rows have a `put`
    function;
  - HIGH: page tests posted forms they built themselves → R5 and R6 tests read the rendered fold
    tokens, hidden `group`/`value` and `hx-target` of each lane, check them against that lane,
    and post exactly what was rendered;
  - MEDIUM: R6 under a split rule rests on a tripwire → the pin moves into `tests/test_editing.py`,
    and § 5 asks the sign-off to accept it, since `settle` doesn't answer "may assign" per project;
  - MEDIUM: `data-lane` versus `data-sortable-tasks` was contradictory → `data-lane` always,
    Sortable only on `data-sortable-tasks`, tested absent for viewers and while sorted;
  - MEDIUM: R10 tests could not tell a null `group` from a missing one, and didn't pin the loose
    block's place → `"group" in task` asserted with null, on both surfaces; the page's task order
    equals the API's for every key under two sorts;
  - MEDIUM: `forget_section` could strip 19 for 9 → whole-prefix matching, tested with 9 and 19;
  - MEDIUM: quick-add under grouping and nested folds → every folded ancestor opens and posts;
    the add row names its value;
  - MEDIUM: unbounded `group_folds` from crafted posts → the value is `none` or digits, 500
    entries per key at most;
  - LOW: R14 asserts grouped ≤ ungrouped (the GOAL's words) with totals flat in N; R2 is also
    checked in the rendered menu; R12 checks the view-only marks on grouped cells and no `hx-*` in
    any lane header; R13 is checked by layout (one line, truncation, no sideways scroll) for an
    option, a team and a person; counts recount on every swap and a lane at 0 hides; a drop into a
    lane-less section redraws the list; one `autofocus` per section and a defined lane-body id;
    the ungrouped section fold is tested; the live-section filter runs on the writer.

## 5. Risks & open questions

- **Queue drift.** `list-sort` is planned, not built; `rights-before-render` is in build;
  `team-field` has no committed PLAN. The build starts after rebasing onto what landed and follows
  it: the names in `views` and `ordering`, the control partial, `settle`'s final form and the
  `statements` spy's name, the team field's type name and value attribute. If any of them lands
  without what § 2 "What this cycle needs" lists, the build stops and asks.
- **A fold racing a redraw.** Redraws of `#view` wait for pending fold posts; a fold racing a
  redraw from another tab can still draw open until the next load. Self-correcting, not locked.
- **Goldens.** The control's menu gains Group by on every project-list golden: P2 rewrites them
  with the pin's switch and says in its commit body that the diff is confined to the control. A
  change in a section or a row is a finding.
- **Timing (a question for the maintainer, flagged, not decided).** `pytest` on this base: 224
  tests, 41.5 s wall here (the build host's logs: 31–33 s). About 60 new tests at 0.13–0.15 s
  each: +8–11 s. The smoke: +12–18 s on the build host and +16–25 s in CI for step 15 (the job
  stays far inside its timeout).
- **The smoke can't run in this planning sandbox** (it binds 127.0.0.1 and starts Chromium); its
  first run is the build's, then CI's.
- **Stale counts.** Counts are right on every render and recounted in the browser after a drop
  or an add; an edit that changes a row's value leaves the row and the counts until the list
  redraws, as `list-sort` leaves a sorted row.
- **R6 if B19 splits (accepted at plan sign-off, 2026-12-01).** The GOAL assumed `rights-before-render` would settle,
  per page, whether the viewer may assign and set field values in the project; as built it
  settles `task`, `project` and `field` (the library field) only. Today the project answer is
  exactly R6's "may set", so the design meets R6 as worded. If the rule ever splits, the pin in
  `tests/test_editing.py` fails beside the rule and the route refuses the write; the page would
  need a settled "may assign" then. Ruled: the pin plus the refusal inside the write is what
  "R6 still holds" means for this cycle; no edit to `editing.py` or `http.py`.
- **A stale own grouping (ruled at plan sign-off, 2026-12-01):** it falls back to the project's
  default, then to none, as `list-sort`'s stale sort does; GOAL R9 is reworded and carries the
  Clarification.
- No open question blocks the build.

## 6. Verification strategy

"The base" for red/green is the tree after the rebase onto the earlier cycles, before P1. Each
new test says in its docstring what it pins. Page tests read what the page rendered (fold tokens,
each lane's hidden `group` and `value`, its `hx-target`) and post exactly that, never a form the
test builds itself.

**P1 — `tests/test_list_groups.py`** (the model, the API and the MCP), through
`GET /api/v1/projects/{id}/tasks` and `list_tasks`, on a fixture with two sections and loose
tasks, a single select with an archived option, a person column, a team column, a multi select,
teams and people sharing names, and a manual order that differs from id and name order:

- **R1** (red): grouped by each key, every top-level task appears once, under its section, with
  one lane per value present and none empty; loose tasks are grouped too.
- **R2** (red): each of none, team, assignee and every single-select, person and team column is
  accepted; `grouping.choices` equals that set by name, with no multi-select, text, date or
  hidden column.
- **R4** (red): lanes in option order (moving an option re-orders; an archived option keeps its
  place), by name ignoring case for the rest, two of one name as two lanes, "No value" last;
  within a lane, the sort's order, and under the manual order the section's order.
- **R9** (red), on the API and the MCP, each case beside a control that isn't stale:
  - **a stale own grouping**: a person's own grouping on a field later removed from the project,
    under a usable project default, gives the default's grouping (each task's `group` names the
    default's key), with no error; with no default, an ungrouped answer with no `group` member;
  - **a stale default**: the project's default on a removed field, for a person with no own
    grouping, gives an ungrouped answer with no `group` member; a person whose own grouping is
    stale too gets the same;
  - the store rows are kept, and re-adding the column brings each grouping back; a person's own
    `none` still overrides a usable default.
- **R10** (red): a given group orders loose tasks first, then each section, then lane, then sort;
  each task has a `group` key (`"group" in task`), `{key, id, name}` or `null` for "No value",
  on `/api/v1` and on the MCP alike; no `group` is the caller's view (none; the default; their
  own; their own over the default; another person's own never); `none` answers with no `group`
  member; a given group is never stored (`PRAGMA data_version` unchanged).
- **R11** (red): an unknown id, another project's field, a private project's real field, an
  archived field, a multi select, a text field, `field:`, `field:٣`, `Team`, and `""` each get a
  400 whose text is the template with the value as sent; a private project's real id and a
  never-used id differ only in the echoed text; the MCP's tool error has the same words; a group
  on a project the caller can't see is a 404, beside the same request on a visible one (200).
- Every phase's gate: nothing under `src/cairn/db/migrations/` differs from `origin/main`.

**P2 — `tests/test_group_view.py`** (the page, its control, add rows, view-only, R14), plus
`tests/test_editing.py`:

- **R1, R3** (red): a grouped page has a lane per value per section, each header drawing the
  option pill, the team pill, the person's avatar and name, or "No value", with the right count,
  and no `hx-*` attribute in any lane header; an empty section shows one plain add row and no
  lane. **Order equality**: for every grouping key under the manual order and under `due:desc`,
  the task ids in the page's order equal the API's.
- **R2** (red): the rendered Group by block lists exactly the choices, by name, with no
  multi-select, text or date column and no column the project doesn't show.
- **R6** (red): an editor sees an add row in every lane but an archived option's and a disabled
  person's; for assignee, owning team, a single select, a person and a team field, the test reads
  each lane's rendered form, checks its `group`, `value` and `hx-target` name that lane, posts it,
  and the task is in that section with the value set, its history "created" and the value; the
  "No value" lane's form sets nothing; a non-editor's post is a 403 with nothing written; a bad
  `group` is a 400 with nothing written; with `editing.can_edit` patched to refuse `ASSIGN`, a
  post to an assignee lane is refused and leaves no task.
- **R8** (red): the label with and without grouping; the Group by block for every viewer, each
  item posting its key; "Make this the project's view" posts sort and group, logs one `group`
  activity row, and people without their own grouping see it; "Reset" shows with an own grouping
  and drops it, and the person's folds survive it.
- **R9** (red), on the page: a person's own grouping on a removed column, under a usable
  default, renders the default's lanes, 200, the control naming the default's grouping and
  "Reset" offered (the own row is still there); a stale default with no own row renders
  ungrouped, 200, the control naming no grouping and marking None; both stale, the same.
- **R12** (red): a view-only person's grouped page has headers, counts and fold toggles, every
  cell with the view-only marks, and no add row, grip, `data-sortable` or `hx-post` edit control
  (`edit_controls` empty).
- **R14** (red on the base by its precondition): the page grouped by each key has lanes, and its
  rights-statement count is at most the ungrouped page's, as an editor and as a view-only
  person, at N = 2 and N = 40, with totals flat in N as lanes multiply; no unsettled ask.
- `tests/test_editing.py`: the walk's form gains `group`; `/view/default` stays walked; **the B19
  pin**: for every person in the rights matrix, `can_edit(P, PROJECT)` equals `can_edit(t,
  ASSIGN)` and `can_edit(t, TASK)` for a task just made in P (deviation row 1).

**P3 — `tests/test_group_folds.py`** (folds and moves):

- **R5** (red): a person folds a section on an ungrouped list, and a section and a lane on a
  grouped one, including as a view-only person, posting the tokens the page rendered; a fresh
  sign-in as them (another client) sees each drawn folded (`is-folded`, `aria-expanded="false"`
  in the HTML); another person sees none; the same value's lane in another section stays open;
  unfolding removes it; a repeated post is idempotent; a section of another project and a private
  project are 404s; a lane value that isn't `none` or digits is a 400; more than 500 entries keep
  the newest 500; folding sections 9 and 19 then deleting 9 leaves 19 folded, and a new section
  that reuses id 9 draws open; reset keeps folds.
- **R7** (red): every lane's `.rows` carries `data-lane="<key>:<value>"`, equal across sections
  for one value and different between values; `data-sortable-tasks` is on lanes only for an
  editor under the manual order, never for a viewer or under a sort; only an empty grouped
  section's `.rows` carries `data-lane-any`; a move between two lane neighbours with other lanes'
  tasks between them keeps the lane's order on reload; a move into the same value's lane of
  another section changes the section, not the value.
- `tests/test_editing.py`: the fold route joins `ALLOWED` as "your own view of a project".

**P4 — the browser smoke**, `tests/browser/grouping.py`, step 15 on 127.0.0.1:8795, its own
data. Desktop (1440 × 960): group by a single select from the control; lanes and counts; fold a
lane and a section, and the lane's count still shows while folded; reload keeps them, drawn
folded; fold and change the grouping at once, then reload: the fold is kept; a second context as
the same person sees them, another person doesn't; a browser with an old `cairn:folded` entry
draws the section open; add in a lane and see the value in its cell; quick-add opens a folded
lane and its section; drag within a lane and into the same value's lane of another section, kept
on reload; **refused drops**: dragging onto another value's lane (same section and another) and
onto a non-empty section without that value's lane sends no `/t/*/move` request and the row
stays where it was; each lane's Sortable group name is shared only by its value, and only a
`data-lane-any` list has a `put` function; a view-only person: headers, counts, folds, no add
rows, no grips. Phone (375 × 812, touch): for an option, a team and a person lane with long
names, the toggle is at least 44 px tall, the value, name and count rectangles overlap vertically
(one line), the name truncates (`scrollWidth > clientWidth`), and the page doesn't scroll
sideways (R13). `--shots`: `group-desk-light`, `group-desk-dark`, `group-phone-light`,
`group-phone-dark`, a scene shaped like the approved mockup so the two compare like for like: two
sections, grouped by a single select with three coloured options and a "No value" lane, one lane
folded, sorted by due date, at 1440 px and 375 px wide, light and dark. The full verify runs at
P4's end.

What no gate sees, for a human (a checklist item in P4): the four screenshots set beside the
approved subheads mockup (§ 2, Visual design) at both widths and in both themes match it: the
header's inset, hairline and no hover fill, the 12 px chevron, the 13 px pill, the count, the
outlined "No value" pill, the folded chevron, rows not indented, the add row under the rows; and
they read well (pills and avatars, counts, the control's label); folding and dragging feel right
with a thumb; § Invariants 2's amended bullet reads plainly.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
