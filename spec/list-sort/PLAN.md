# PLAN — Sort the list, and remember each person's view

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

A project's list keeps its manual order until someone picks a sort. A person's choice is kept on
the server in a new view-settings store, per person and per project, one row per setting; a
project's editors can make a sort, or no sort, the project's default view. Sorting is a stable
Python sort over the rows the list query already returns, so ties keep the manual order, the
query and its index check stay as they are, and `/api/v1` and the MCP's `list_tasks` share the
same function and the same one-string `sort` parameter. While a list is sorted it is drawn
without task grips or a task Sortable, so nothing can drag and the stored positions never move.
Three phases: the store, the order and the API pair; the list page; the browser smoke.

## 2. Design

### What people see

- **The control.** Beside the "View only" pill (or where it would be), every viewer gets one
  button naming the list's order: "Manual order", or the sort and an arrow ("Due date ↑"). It
  opens a menu (a popover, like the column menus) listing every sort key of R1 (the seven built-in
  keys and each of the project's field columns, by name), and:
  - **Ascending** and **Descending** while a sort is on, each posting the current key with that
    direction; picking a key posts it ascending (R1, R8);
  - **Clear sort** while a sort is on (back to the manual order; R8);
  - **Reset to the project's view** while the person has their own sort setting (R10);
  - **Make this the project's view**, always, for the project's editors only (R11): it makes the
    order the editor sees, sorted or manual, the default. When that is already the default it
    changes nothing and logs nothing. It is not drawn for anyone else.
- **Column names.** On a wide screen, "Task name", "Assignee", "Due date" and each field column's
  name become buttons that sort by that column, ascending, or reverse it when it is already the
  sort; the sorted column shows an arrow, no other does (R7). They work for every viewer. An
  editor still opens a field's column menu, from a chevron button beside its name.
- **No drag while sorted.** A sorted list draws no task grip (its slot stays, empty) and no
  Sortable for tasks; sections still drag (R6). Clearing the sort shows the dragged order again,
  untouched. Under the manual order, editors drag exactly as today (R5).
- **Rows stay put until the list redraws** (Q5). An edit redraws its row in place and an added
  task is appended to its section, as today; neither ever shows a grip while the list is sorted.
- **At phone width** the column names are hidden as today; the control stays in the header, 44 px
  each way at least, and the header wraps rather than scrolling sideways (R8).
- **The upgrade changes nothing visible** (R12): no project has a sort until someone picks one.

### The database: migration `008_view_settings.sql`

Two new tables, nothing else. No stored row changes and the migration writes no rows: a project
with no rows here shows the manual order, exactly as before. Research's
[01 § 2](research/01-view-store.md) compares the shapes; the reasons for this one are below.

```sql
-- Cairn's schema, version 8: how each person sees a project's list, kept on the server.
--
-- Additive only: two new tables and an index; no stored row changes. A project with no rows
-- here shows the manual order, as every project did before.

-- A project's default view, set by its editors: one row per setting, `value` JSON. No row
-- means the setting's own default (for `sort`, the manual order).
CREATE TABLE view_default (
    project_id INTEGER NOT NULL REFERENCES project (id),
    key        TEXT    NOT NULL CHECK (key GLOB '[a-z]*' AND key NOT GLOB '*[^a-z_]*'),
    value      TEXT    NOT NULL CHECK (json_valid(value)),
    updated_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (project_id, key)
) STRICT, WITHOUT ROWID;

-- One person's own settings for one project, each overriding the default on its own (a
-- setting with no row here follows view_default), and their own list state.
CREATE TABLE view_personal (
    project_id INTEGER NOT NULL REFERENCES project (id),
    user_id    INTEGER NOT NULL REFERENCES user (id),
    key        TEXT    NOT NULL CHECK (key GLOB '[a-z]*' AND key NOT GLOB '*[^a-z_]*'),
    value      TEXT    NOT NULL CHECK (json_valid(value)),
    updated_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (project_id, user_id, key)
) STRICT, WITHOUT ROWID;
CREATE INDEX view_personal_user ON view_personal (user_id);
```

- **Why two tables.** The default and a person's override are different acts under different
  rules (an editor's change with an activity row; anyone's own choice with none), and one table
  with a NULL user for the default can't be upserted: SQLite treats NULLs as distinct in `UNIQUE`
  and `ON CONFLICT`, and a `user_id = 0` sentinel breaks the foreign key (probed, 01 § 2).
- **Why one row per setting.** Each setting is overridden on its own (Q3): a missing personal
  row falls through to the default. A reset deletes exactly the rows it should. A later setting
  is a new key, with no migration.
- **Why the key's CHECK guards only its form.** SQLite can't widen a CHECK without rebuilding the
  table, which § Invariants 3 treats as a rewrite. The set of keys lives in Python.
- **Every foreign-key column is indexed** (`001_initial.sql`'s convention): `project_id` leads
  both primary keys, and `user_id` has its own index. Nothing that a row names is ever
  hard-deleted (projects archive, people are disabled), so the keys never block anything.
- `migrate.py` runs the file in one transaction with its backup first, as for every migration.
  No table is rebuilt, so `PRAGMA foreign_keys` never matters.

### The store: `src/cairn/db/views.py`

Plain SQL, connection first, like every `cairn.db` module.

- **Two kinds of key.** `VIEW_KEYS = ("sort",)`: settings with a project default, which "Reset
  to the project's view" drops. List state (folds, expanded rows; later cycles) is personal only,
  has no default and survives a reset. See § Extension.
- `effective(conn, project_id, user_id) -> View`: one read (the person's rows, then the defaults
  they haven't overridden; index searches only, 01 § 3). `View.values` maps key to value;
  `View.own` is the keys the person has their own row for.
- `set_own(conn, project_id, user_id, key, value)`: one upsert.
- `drop_own(conn, project_id, user_id, keys)`; `reset(…)` is `drop_own(…, VIEW_KEYS)`.
- `default(conn, project_id, key)` and `set_default(conn, project_id, key, value, unset)`, which
  returns the value before and deletes the row when the value is the setting's own default
  (`unset`, `"manual"` for sort), so "no row" stays the one way to say manual (R12).
- Reads run on the per-thread read-only connection; every write is one statement inside the
  route's `db.write()` (§ Invariants 3).

### The order: `src/cairn/db/ordering.py`

- **One encoding everywhere** ([00 § 3](research/00-digest.md)). A sort is one string:
  `manual`, or `<key>:asc` / `<key>:desc`, keys `due`, `title`, `assignee`, `team`, `start`,
  `created`, `completed`, `field:<id>`. On the wire a bare `<key>` means ascending. The store
  keeps the canonical form as a JSON string (`"due:asc"`, `"manual"`); the activity row, the web's
  buttons, `/api/v1` and `list_tasks` all use the same strings.
- `Sort(key, direction)` with `Sort.MANUAL` and `str(sort)` the canonical text;
  `parse(text, columns) -> Sort` raises `tasks.Invalid('sort: "<as sent>" isn't one of this
  list's sorts.')` for anything not in the project's sorts. The set is built from the live
  columns (`fields.columns`), so a missing field, another project's, a hidden one or an archived
  one all read the same (R13, § Invariants 1).
- `resolve(stored, columns) -> Sort | None`: a stored sort whose key is no longer one of the
  project's sorts is ignored (`None`), with no error and no write (reads are read-only); the row
  stays, so re-adding the column brings the sort back.
- `current(conn, project_id, user_id, columns) -> (Sort, own)`: **the one helper** every caller
  uses (`list_context`, `row_context`, `add_task`, `tasks_of_project`). It reads
  `views.effective` and resolves: the person's own sort if usable, else the project's default if
  usable, else manual (an ignored value falls through, deviation row 3). `own` says whether the
  person has a `sort` row. Nothing else turns a stored value into a sort, so the list and a
  redrawn row can't disagree.
- `ordered(conn, rows, sort, columns, values) -> list`: a stable sort of any list-shaped rows.
  Valued rows are sorted by the key, ascending or with `reverse=True` (stable both ways, probed);
  rows with no value follow, in their incoming order (R3). Ties therefore keep the manual order
  (Q2). Rows are sorted flat and grouped by section afterwards, which keeps order, so sections
  keep their order, loose tasks come first and no task leaves its section (R4) without the
  function knowing about sections; subtask-rows can call it on a parent's subtasks as they are.

| Key | Compared by (empty means no value: last both ways) |
|---|---|
| `due` | `(due_date, untimed, due_time)`: by date, timed tasks by time before untimed ones on the same date, as My Tasks orders them; empty when there is no date |
| `title` | the title, `casefold()` |
| `assignee`, `team` | the assignee's display name, the owning team's name, `casefold()` |
| `start`, `created`, `completed` | the stored ISO text (`start_date`, `created_at`, `completed_at`), which compares chronologically |
| text field | the text, `casefold()` (deviation row 1) |
| number field | the number |
| date, date-and-time field | the stored ISO text |
| single select | the option's place in the field's option order, archived options included |
| multi select | the tuple of the chosen options' places, in option order (Q6; deviation row 2) |
| person field | the person's display name, `casefold()` |
| team field (team-field) | the team's name, `casefold()` |

- The list rows need two more columns: `t.start_date, t.created_at` join `_ROW_COLUMNS` in
  `src/cairn/db/tasks.py`. The list query's plan is unchanged (probed, 02 § 1), and
  `tests/test_projects.py`'s EXPLAIN check on `LIST_QUERY` stays as it is.
- Option places come from `fields.options(conn, field_id, archived=True)` (one small query, only
  for a select sort); every other field value comes from the `fields.values_of` read the list
  already makes.

### The list page (`src/cairn/web/routes/projects.py`, templates, CSS)

- `list_context` gets the viewer's sort from `ordering.current`, reads the values first, orders
  the rows, then groups them by section as today. It adds `sort`,
  `sort_own`, `list_sorted` and the chooser's entries to the context. All of it runs in the
  handler; templates make no new reads.
- **Rights come from `rights-before-render`'s extension point.** That cycle has each list handler
  call `http.settle(request, tasks=…, project=…, fields=…)` before rendering, and templates keep
  reading `can_edit(…)` from the settled answers. This cycle adds no target: the control and the
  column buttons need no right; "Make this the project's view", the grips and the column
  chevrons read the page's one `can_edit(project.id, "project")` answer (`may_change`), and
  "Edit field…" reads the `field` answers already settled. Sorting reorders the same row ids
  `project_page` settles. If that cycle's final form differs from its draft, the build follows
  what landed; the rule is the same: no new read during render.
- **Redrawn rows know the sort.** `row_context` and `add_task` (`routes/tasks.py`) call
  `ordering.current` for the row's project and pass `list_sorted`, so a row redrawn on its own
  draws no grip while the list is sorted (R6). That covers every path that draws `task_row.html`
  in a project: add task, complete (from a row, the pane and a subtask's parent), update from
  the row or the pane (its out-of-band copy), add subtask (the parent row), homes, history
  restore, attachments' out-of-band row, and a field value. `task_row.html`'s `may_move` gains
  `and not list_sorted`; `section.html` omits `data-sortable-tasks` while sorted; `list.html`
  marks `.list` with `data-sorted`. No script change: no Sortable is made where there is no
  `data-sortable-tasks`. A CSS line hides a grip inside `.list[data-sorted]` with
  `visibility: hidden` as a fallback (never `display: none`, which would shift the cells).
- **Routes**, in a new `src/cairn/web/routes/views.py`. Each calls `project_or_404` first, so a
  project the person can't see is a 404 like a missing one (R14), and each answers with the list
  as the page shows it now: the helper now in `routes/fields.py` as `_list`, moved into
  `routes/views.py` as `current_list` and imported by `fields.py` (it keeps "Show completed" and
  an open pane). A new module, not `projects.py`: the helper needs `pane_context` from
  `routes/tasks.py`, which imports `projects.py`; nothing imports `fields.py` or the new module,
  so no cycle forms.
  - `POST /p/{id}/view` (`sort=<text>`): parse against the project's columns (a bad value is a
    400 with the sentence), then `views.set_own`. No editing right, no activity row (R9).
  - `POST /p/{id}/view/reset`: `views.reset` (R10).
  - `POST /p/{id}/view/default` (`sort=<text>`, the order the editor sees): first
    `editing.require(…, Action.PROJECT, "its default view")`, which refuses with a 403 naming the
    rule (R11); then parse, and in one write `views.set_default`, one
    `activity.project(…, "sort", before, after)` row (equal values write none, as everywhere),
    and `views.drop_own(…, ["sort"])` for the editor, who now follows the project's view
    (deviation row 4).
- **The control** is a new partial, `components/view_control.html`, included after the pills in
  `list.html`. Its items are buttons posting `{"sort": …}` to `#view`. The chooser's popover id is
  `view-<project id>`.
- **Column buttons.** `list.html`'s head: the three fixed names and each field's name become
  `.list__sort` buttons posting the column's sort (`asc`, or `desc` when it is the current
  `asc`, whether that sort is the person's own or the project's default; any other column posts
  its own key ascending), with `aria-label` naming the sort and an arrow on the sorted column
  only, ↑ ascending and ↓ descending. A field's
  `<span class="list__col-name">` stays as it is inside its button; for editors the chevron is
  its own `popovertarget="col-<id>"` button beside it, so the column menu is still reachable.
- **CSS** (`static/css/cairn.css`): the control (`.view-sort`, its label truncated with an
  ellipsis); `.view__title` wraps below 720 px; the head's sort buttons and arrow; under
  `(pointer: coarse)` where the head shows, a 44 px target for each `.list__sort` button and the
  chevron (the ring `.section__toggle` uses, so a narrow field column still fits both); the grip
  fallback above.
  `assets.VERSION` hashes `static/`, so nothing is bumped by hand.

### `/api/v1` and the MCP (R13; § Invariants 7)

- `tasks_of_project(conn, me, project_id, *, completed=False, sort=None)`
  (`src/cairn/web/api/read.py`): after `project_or_404`, a given `sort` is parsed (400 with the
  sentence on the API, the same words as a tool error on the MCP, both from `tasks.Invalid`); no
  `sort` means the caller's own view through `ordering.current`: their own setting, else the
  project's default, else manual (Q4), read on the read-only connection. A given `sort` is used
  for that answer only and never stored. Rows are ordered by `ordering.ordered`, then the
  existing stable sort by section rank runs as today.
- `project_tasks` gains `sort: FromQuery[str | None] = None` and passes it on.
- `list_tasks` (`src/cairn/web/mcp.py`) gains `sort: Annotated[str | None, Field(description=…)]
  = None`, declared inline, and passes it on. The tool stays thin: it calls the `/api/v1`
  function as the key's owner.
- **Narrow, for the queue.** `mcp-field-tools` lands before this cycle in the same files. This
  cycle touches only `list_tasks` (signature, docstring, one call), `project_tasks`'s parameters
  and `tasks_of_project`'s body, the existing `list_tasks` and `GET /projects/{id}/tasks` rows in
  `docs/mcp.md` and `docs/api.md`, and one new paragraph in `docs/api.md` after the task shape.
  `INSTRUCTIONS`, the argument aliases and `ROUTES` stay untouched.
- The API and MCP never read or write view settings themselves (non-goal); the default order is
  the only thing they take from the store.

### Extension: view settings

The store is the one place later cycles keep list settings and list state. Neither
`section-groups` nor `subtask-rows` needs a migration of its own for it: each adds keys in
`cairn.db.views`, and the rows go in the tables above.

- **The rule for a new key.** A key is lowercase letters and `_`; its value is JSON. A key with a
  project default joins `VIEW_KEYS`: editors set its default (with an activity row named after
  the key), a person overrides it on its own (Q3), and "Reset to the project's view" drops the
  person's row. A key without one is personal list state: only `view_personal` holds it, it has
  no default, and reset leaves it alone. A value the list can no longer use (a field no longer a
  column, a section deleted, a task trashed) is ignored when the list is drawn, never an error.
- **`section-groups`** adds:
  - `group`, a view key (`VIEW_KEYS = ("sort", "group")`). Value: `"none"`, `"team"`,
    `"assignee"` or `"field:<id>"`, the same `field:<id>` token as sort. No default row means
    ungrouped; a person's `"none"` row overrides a grouped default. The project's default is set
    through the same `/view/default` route (its body gains `group`), logged as `group`. A grouping
    that is no longer groupable reads as none (its R9), as a stale sort reads as manual.
  - `section_folds`, list state: a JSON array of the section ids the person has folded. It
    replaces today's `localStorage` folds (its non-goals: they aren't carried over).
  - `group_folds`, list state: a JSON array of `"<section id or none>/<group key>/<value id or
    none>"` strings, so a fold belongs to one lane in one section (its Q5), and folds made under
    another grouping simply don't match.
  - Each fold toggle is one read and one upsert of that person's row inside one `db.write()`.
    No new index: every read is the (project, user) prefix of the primary key.
- **`subtask-rows`** adds:
  - `expanded`, list state: a JSON array of task ids. Its route checks the task's visibility
    first and answers 404 for one the person can't see (its R7). The write drops ids that are no
    longer live tasks in the project, so the array stays bounded; the list ignores ids it doesn't
    draw.
  - It stays out of reset: it is list state with no project default (its non-goals rule one out).
- **Reset and Q3.** In this cycle the only setting is `sort`, so "drops all of their own settings"
  (Q3) and "drops `VIEW_KEYS`" are the same thing. section-groups' GOAL already rules folds out of
  the reset; list state is kept out by the rule above so expanded rows follow folds. Whether
  that reading of Q3 holds for list state is a question for those cycles' gates (PLAN § 5), and
  if it is ruled the other way, `reset` drops every personal row instead: one line, no schema.
- **Their sort** comes from here too: `ordering.ordered` takes any list-shaped rows, so
  `subtask-rows` orders a parent's subtasks with the view's sort (its R6), and `section-groups`
  orders each lane's tasks with it (its R4).

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `ordering`'s keys (seven built-in, `field:<id>` for each column) and directions; the chooser lists them all |
| R2 | `ordering.ordered`'s comparison per key (the table above); `_ROW_COLUMNS` gains `start_date`, `created_at` |
| R3 | `ordered` sorts valued rows only; empty rows follow in manual order, both directions |
| R4 | sort the flat rows, then group by section (list) or by section rank (API); stable, so sections and loose tasks keep their places |
| R5 | no store row means manual; `LIST_QUERY` and its order unchanged; grips and `data-sortable-tasks` as today while unsorted |
| R6 | while sorted: no task grip, no `data-sortable-tasks`, also in redrawn rows (`row_context`, `add_task`); sorting never writes `task_home` |
| R7 | `.list__sort` buttons on the four kinds of column name, arrow on the sorted one only, every viewer; the field chevron kept for editors |
| R8 | `components/view_control.html` beside the pill for every viewer, "Clear sort" while sorted; CSS for 44 px and a wrapping header at phone width |
| R9 | `POST /p/{id}/view` → `views.set_own`; no `editing` ask, no activity; in the route walk's allow-list with its reason |
| R10 | "Reset to the project's view" while `sort` is in `View.own`; `POST /p/{id}/view/reset` → `views.reset`; no row then follows the default |
| R11 | `POST /p/{id}/view/default`: `editing.require` (403 naming the rule), `views.set_default`, one `activity.project(…, "sort", …)` row; the item drawn only under `may_change` |
| R12 | migration `008` adds tables only and writes no rows; no row means manual; an upgrade test over real rows |
| R13 | `sort` on `project_tasks` and `list_tasks`, parsed once in `tasks_of_project`; default from `views.effective`; one `Invalid` sentence; both docs |
| R14 | every view route calls `project_or_404` before anything else; `tasks_of_project` already does |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against `AGENTS.md` § Invariants before research and again against this design.

- **§ 1 Visibility** — every view route and the API's sort go through `project_or_404`
  (`visibility.can_see_project`) first: an unseen project is a 404 whatever the body (R14). The
  sort's refusal is built from the request's text and the project's own columns, never from a
  field lookup, so it never says whether a field exists elsewhere. Stored settings are only ever
  read for a project the person can see.
- **§ 2 Editing and the activity log** — the project's default view is a change to the project:
  `editing.require(…, Action.PROJECT, …)` before the write, a 403 naming the rule, and one
  activity row (who, when, `sort`, before and after, `via_api` from the actor) in the same
  transaction. A person's own view is not a change to the project or a task: it needs only
  visibility and writes no activity (R9), and its two routes join the route walk's allow-list
  with that reason; the walk keeps walking `/view/default`. Templates draw "Make this the
  project's view" only under `can_edit(project.id, "project")`, never as a disabled control.
  § Invariants 2 gains one bullet saying so (§ Conventions: a design change updates § Invariants).
- **§ 3 The database** — one additive migration, two new tables, no rebuild, no stored row
  changed; `STRICT`, instants by the schema's convention, every foreign key indexed. Writes are
  one statement each inside `db.write()`; nothing slow inside them (parsing and the column read
  happen on the reader first). Reads are on the per-thread `query_only` connections.
- **§ 7 The MCP** — `list_tasks` gains one argument and stays a thin call to `tasks_of_project`
  as the key's owner; it stays read-only (`read_only=True`). No new tool.
- **§ 8 The interface** — `GET /p/{id}` reads the store, so the URL loads by itself sorted as
  the person left it; the routes answer the list block through `page()`. One set of templates
  for every width; the control is 44 px at phone width and nothing is reachable only by hover
  (column sorting is also in the control, the only way at phone width). No new script or vendored
  file.
- **§ 9 Tests** — per-test data directories; made-up people at `example.org`; the new smoke step
  binds 127.0.0.1 on its own port.
- **§ Conventions** — two new modules join `docs/architecture.md`'s map in the commit that adds
  them; `docs/api.md` and `docs/mcp.md` change with the parameter; `README.md` names the sort in
  the same commit as the list's control; no R/P ids in source.
- High-blast-radius paths touched: `src/cairn/db/migrations/` (one new file) and
  `src/cairn/web/mcp.py` (one tool's signature). `editing.py` and `visibility.py` are called,
  not changed.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. A text field sorts by its text, ignoring case (`casefold`). | R1 makes every custom field a key; R2 gives an order for each type but text. | Sorting text case-sensitively (or by SQLite `NOCASE`, ASCII only) would contradict how R2 sorts every other name and title. |
| 2. A multi select whose chosen options are a prefix of another's sorts first: `{A}` before `{A, B}`. | Q6 orders by the earliest chosen option, "then by the next"; a task with no next option has run out first. | Treating a missing next option as last would put `{A, B}` before `{A}` ascending, which reads backwards next to every dictionary order. |
| 3. A stored sort naming a field that is no longer a column is ignored, silently, and its row kept: a person's own falls through to the project's default, a default to the manual order. The list, redrawn rows and the API read it through one helper (`ordering.current`). | The GOAL doesn't say; R1's sorts are the project's columns, and R13's error is for a request, not a stored choice. section-groups R9 rules the same for a stale grouping. | Refusing to draw, or deleting the row when a column is removed, makes removing a column break or rewrite everyone's view; reading a stale own sort as manual would pin the person to an order they never picked, instead of the project's view. |
| 4. Making the project's view also drops the editor's own `sort` row. | After "Make this the project's view" the editor is on the project's view, and follows its later changes like everyone without a setting (R10, R11). | Keeping the row would leave the editor pinned to a copy of the default, with a "Reset" that changes nothing visible. |
| 5. `tests/test_editing.py`'s `edit_controls` exempts `hx-post` to exactly `/p/<id>/view` and `/p/<id>/view/reset`, as it exempts comments: the pattern is anchored at the closing quote (`hx-post="/p/\d+/view(/reset)?"`), so `/view/default` still counts as an edit control. | R7–R9 give every viewer, view-only included, buttons that post their own view; the test counts any non-comment `hx-post` as an edit control. | Drawing the control without `hx-post` (plain links, a GET with the sort in the URL) would put the sort in the URL, which R9 keeps on the server. |

Each row read against the R-IDs it touches: rows 1 and 2 add an order where R2 and Q6 leave one
open and narrow nothing; row 3 applies to stored settings only and leaves R13's request errors
as worded, and its fall-through keeps R10's "follow the project's view" for a person whose own
choice can no longer apply; row 4 changes only the acting editor's own setting, after the
default R11 asks for, and the R11 test shows no one else's changes;
row 5 narrows a test's net to the two routes R9 says need no rights, and the walk still checks
every other route (R11's included).

## 4. Rabbit holes (resolved)

- **The store's shape, and a NULL user for the default** → two tables with plain primary keys;
  a NULL user can't be upserted, a `0` sentinel breaks the foreign key; the key's CHECK guards
  form only, so later cycles need no migration ([01](research/01-view-store.md)).
- **Sorting in SQL or in Python** → Python: stable ties (Q2), Unicode case folding, field values
  already read, a team field is one more case, and `LIST_QUERY`'s no-temp-B-tree check survives
  ([02 § 3](research/02-ordering.md)).
- **Descending with empty values last and ties kept** → sort the valued rows with
  `reverse=True` (stable, probed) and append the empty rows in their manual order
  ([02 § 3](research/02-ordering.md)).
- **Rows redrawn alone showing a grip under a sort** → `row_context` and `add_task` read the
  person's sort and pass `list_sorted` ([02 § 5](research/02-ordering.md),
  [03 § 2](research/03-list-ui.md)).
- **The view-only test counting the new buttons as edit controls** → exempt the two personal
  routes, as comments are; keep `list__col-name` spans as `test_fields.py` reads them
  ([03 § 4](research/03-list-ui.md)).
- **One error, the same words on both surfaces, never leaking a field** → `tasks.Invalid` in
  `tasks_of_project`, checked against live columns after `project_or_404`
  ([04 § 2](research/04-api-mcp.md)).
- **Staying out of `mcp-field-tools`' way** → only `list_tasks`, `project_tasks` and
  `tasks_of_project`, and the two docs rows plus one paragraph ([04 § 7](research/04-api-mcp.md)).
- **Contradictions between the briefs** (one string or two parameters; the activity name; the
  error wording) → settled in [00](research/00-digest.md).
- **Adversarial review** (one fresh reviewer over GOAL and this design, hunting tests that pass
  while the feature is broken). It ran, and these changes came of it:
  - "Make this the project's view" is drawn for every editor, always, not only while they have
    their own sort (that condition was a precondition R11 doesn't have; a non-editor with no own
    row would also have hidden a broken gate);
  - the `edit_controls` exemption is anchored so `/view/default` still counts (row 5); the R11
    test gives the non-editor an own sort before checking the item is absent, beside an editor
    who sees it;
  - one helper (`ordering.current`) for the list, redrawn rows and the API, so a stale sort can't
    make them disagree (row 3 now falls through to the default);
  - the redraw test covers every path that draws a project row, as an editor sending `p`,
    each paired with the same request under the manual order showing the grip;
  - ties keep the manual order in both directions, tested on a fixture whose manual order
    differs from id and creation order;
  - the R11 test has a third person whose own sort survives the editor's default changes; "Clear
    sort" is tested under a sorted default; a request's `sort` is shown never to be stored;
  - the upgrade test compares the rendered order, page and API, for owner and non-owner;
  - the view routes live in a new `routes/views.py` (moving the list helper into
    `routes/projects.py` would have made an import cycle through `routes/tasks.py`);
  - coarse-pointer 44 px targets for the head's sort buttons, and smoke checks that count grips
    in the DOM (not their visibility) and open a field's menu from its chevron;
  - the R2 test checks case only ("ignoring letter case"), not where accented letters fall.

## 5. Risks & open questions

- **Queue drift.** This plan is written against `main` and the earlier cycles' GOALs and drafts:
  `rights-before-render`'s PLAN was not yet committed when this was written, `team-field`'s value
  shape isn't designed, and `mcp-field-tools` has no PLAN. The build starts after rebasing onto
  what landed and follows it: `settle`'s final name and arguments, the team field's value
  attribute (sorted by the team's name, as the person field by display name), and wherever
  `mcp-field-tools` left `list_tasks`. If `team-field` lands without a `007`, this migration is
  `007`; the upgrade test finds the migration by name, not number.
- **HTML pins from `rights-before-render`.** That cycle pins the list pages' and row fragments'
  HTML in golden files and says later cycles that change the list's HTML rewrite them on purpose.
  This cycle changes the header and the column names for every viewer, so P2 rewrites them with
  the pin's own switch and its commit body says which changes are expected; a golden that
  changes anywhere else is a finding, not a rewrite.
- **The browser smoke can't run in this planning sandbox.** On the base, step 1 timed out
  waiting for the sign-in page (no step passed), so the smoke's time here is unmeasured and
  the new step's first full run is the build's (or CI's). The research's CI figure: about 68 s
  of steps, 6 min 45 s for the job.
- **Suite time.** `pytest` on the base: 34.4 s warm (38.1 s with the first sync). Estimate
  after: about +4–6 s (≈ 40 tests through the test client, one upgrade test), so ≈ 39–40 s. The
  smoke: about +10–15 s for the new step. A timing question for the maintainer, flagged, not
  decided here.
- **Two people, one stale tab.** A column button posts the sort the page showed; if the person
  changed their sort in another tab, the click acts on what this tab showed. That is the
  person's own view only; a reload shows the truth.
- **For later gates, not this build: Q3 and list state.** Q3 says "Reset to the project's view"
  drops all of a person's own settings. This cycle has only `sort`, so its reset is exactly that.
  section-groups' GOAL keeps folds out of the reset, and this plan's extension rule keeps all
  list state (folds, expanded rows) out the same way. Recommendation: confirm that reading at
  subtask-rows' plan for expanded rows; no GOAL change here.
- No open question blocks the build.

## 6. Verification strategy

Tests are added in two modules, each red on the base where marked (a test that imports a new
module, or asks for a route or parameter the base ignores, fails there by its assertion or its
import).

**P1 — `tests/test_list_sort.py`** (the order, the store, the upgrade, the API pair), driven
through `GET /api/v1/projects/{id}/tasks` and `list_tasks`, on fixtures whose manual order
differs from every sort (moved with `tasks.move`; `created_at` and `completed_at` stamped):

- **R1** (red): every key, both directions, is accepted and orders the list.
- **R2** (red): per key: due (dates, timed before untimed on a date, as My Tasks), title,
  assignee and team (mixed case, ASCII and non-ASCII case pairs such as `Émile`/`émile`; no
  claim about where accented letters fall), start, created, completed (with completed shown),
  number (`9 < 10 < 100`, negatives), date and date-and-time fields, single select by option
  order (moving an option re-sorts; an archived option keeps its place), multi select (Q6:
  `{A} < {A,B} < {A,C} < {B}`), person, text, and the team field as landed.
- **R3** (red): empty values last, ascending and descending, in manual order among themselves.
- **Q2 ties** (red): tasks with equal values keep the manual order, ascending and descending,
  on a fixture whose manual order differs from both id and creation order (so a reversed sort,
  or ties by id or by `created_at`, fails).
- **R4** (red): two sections and loose tasks under `due:desc`: loose first, sections in their
  order, each section's tasks sorted, none outside its section.
- **R5** (pin, green on base): no sort and `sort=manual` give the dragged order; the existing
  `test_project_tasks_in_list_order_with_completed_on_request` passes unchanged.
- **R12** (red): the upgrade: a database built from every migration below the store's, filled
  with real rows (sections, loose tasks, completed, a subtask, a task in two projects, a trashed
  one, moved positions), migrated: the new migration alone ran, a pre-migration backup exists,
  the whole `task_home` table is identical, the new tables are empty, and the rendered order
  (`GET /p/{id}` and the API with no sort, for the owner and for someone else) equals the
  pre-upgrade `LIST_QUERY` order by section, on a fixture whose manual order differs from its due
  order. A project made after the upgrade has no rows and renders its manual order too.
- **R13** (red): a given sort orders the API and the MCP alike; no sort gives the caller's own
  view (none, the project's default, their own, their own over the default; another person's
  own sort never drives it); a given sort is never stored (`PRAGMA data_version` unchanged, and
  the next call without one still shows the stored view). `bogus`, `due:sideways`,
  `manual:desc`, `manual:asc`, an empty `sort=`, a missing field, another project's field, a
  private project's real field and an archived field each get a 400 whose text is the template
  with the value as sent; a private project's real field id and a never-used id differ only in
  the echoed id; the MCP's refusal has the same words. A stored own sort on a removed column
  falls through to the project's default, and a stale default to the manual order.
- **R14, the API half** (red): a sort on a project the caller can't see is a 404, good or bad;
  paired with the same request on a visible project answering 200.

**P2 — `tests/test_list_view.py`** (the page and its routes), plus the edits to
`tests/test_editing.py`:

- **R5** (pin, green on base): an editor's manual list has grips and `data-sortable-tasks`, and
  `/t/<id>/move` still moves.
- **R6** (red): a sorted page has no task grip and no `data-sortable-tasks`, section grips stay.
  One parametrised test over every route that draws a project row on its own (add task;
  complete from a row, from the pane and from a subtask, redrawing the parent; update from the
  row and from the pane's out-of-band copy; add subtask; add and remove a home; history restore;
  an attachment's out-of-band row; a field value), as an editor sending `p` the way the list's
  `hx-vals` does: under a sort the row has no grip, and the same request under the manual order
  has one (so a missing `p` or a non-editor can't pass it). Clearing the sort shows the same
  order as before it was picked; `task_home` is byte-identical across sort, clear and reset. An
  editor's redrawn row keeps its grip under a stale sort (row 3).
- **R7** (red): each column name is a sort button for an editor and a view-only viewer; the
  arrow is on the sorted column only (↑ ascending, ↓ descending), and none while sorted by a key
  that isn't a column (owning team). Each button's posted `sort`: the sorted column ascending
  posts descending, descending posts ascending, another column posts its key ascending, and a
  column sorted only by the project's default reverses too. An editor's field still has its
  `popovertarget="col-<id>"` menu.
- **R8** (red): the control names "Manual order" or the sort and direction, for every viewer;
  the chooser lists every key, each posting `<key>:asc`; "Ascending", "Descending" and "Clear
  sort" only while sorted, posting `<current key>:asc`, `<current key>:desc` and `manual`.
- **R9** (red): a view-only person sets their sort; a second sign-in as them sees it; another
  person's list is unchanged; no activity row is written.
- **R10** (red): "Reset to the project's view" only while the person has their own sort; after
  it, they see the default and follow a later change to it. Under a sorted default (`due:asc`), a
  person's "Clear sort" shows them the manual order, "Reset" appears, another person is still
  sorted, and "Reset" brings `due:asc` back.
- **R11** (red): an editor makes a sort, then manual, the project's view: people without their
  own setting see it, one activity row each (`sort`, before and after), and a third person with
  their own sort keeps it, on the page and through the API. "Make this the project's view" is
  drawn for an editor with and without their own sort. A non-editor who has their own sort has no
  such item and no `/view/default` anywhere in the page, and a POST is a 403 naming the rule,
  with nothing changed; the route walk checks `/p/{project_id:int}/view/default` (an assertion
  that it is in `checked`).
- **R14** (red): each view route answers 404 for a private project another person owns, and
  succeeds for a visible one, in the same test.
- `tests/test_editing.py`: the two personal routes join `ALLOWED` with "your own view of a
  project"; the walk's form gains `sort`; `edit_controls`' exemption covers exactly them (row 5);
  `test_a_non_editor_reads_plain_text` gives its view-only person an own sort first, so the page
  it checks carries every personal button and still no edit control; the editor tests pass.

**P3 — the browser smoke**, a new module `tests/browser/sorting.py` run as smoke step 14 on
127.0.0.1:8794, seeded like step 10 (a due order that differs from the manual one):

- desktop (1440 × 960): sort by due date from the control; the arrow on "Due date" only; a
  reload keeps it; a header click reverses; while sorted the DOM holds no `.task-row__grip` and
  `Sortable.get` is null on every `.rows` (counts, not visibility: grips are transparent until
  hover), section grips still there, and a completed row redrawn without a grip; another
  person's list unchanged; an editor's field chevron opens its column menu while a click on the
  field's name sorts; clear back to manual shows the order from before, grips back; an editor
  makes the project's view and the other person sees it; reset.
- phone (375 × 812, touch): the control is at least 44 × 44 px, the header doesn't scroll
  sideways with a long project name and a sort on a long-named field, picking due date sorts the
  rows, no grips in the DOM; clearing restores the manual order.
- `--shots`: a sectioned list sorted by due date at desktop and phone widths, light and dark,
  for the PR's question.

The full verify (`ruff`, `pytest`, the smoke) runs at P3's end.

What no gate sees, for a human (a checklist item in P3): the screenshots read well in both
themes at both widths (the control's label, the arrow, the wrapped header); the chooser is easy
to use with a thumb; and § Invariants 2's new bullet reads plainly beside `docs/architecture.md`.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
