# Research 02 — Ordering semantics, and where to compute them

Anchors are on `main` at 63cb502. Probes ran against a scratch database outside the repo.

## 1. Where each key's value lives

| Key | Stored as | Already on a list row? |
|---|---|---|
| due | `task.due_date` `YYYY-MM-DD`, `task.due_time` `HH:MM` (`001_initial.sql:124-125`; `tasks.clean` keeps 5 chars, `tasks.py:358-362`). `CHECK (due_time IS NULL OR due_date IS NOT NULL)` (`001:131`), so a time never stands alone | yes (`_ROW_COLUMNS`, `tasks.py:33-43`) |
| title | `task.title`, never blank (`clean_title`, `tasks.py:186-192`) | yes |
| assignee | `user.display_name` via `assignee_id` (`001:16`), selected as `assignee_name` | yes |
| team | `team.name` via `team_id`, selected as `team_name` | yes |
| start | `task.start_date` `YYYY-MM-DD` (`001:123`) | **no** |
| created | `task.created_at` UTC `YYYY-MM-DDTHH:MM:SSZ`, NOT NULL (`001:128`) | **no** |
| completed | `task.completed_at`, same format, NULL while open (`001:126`) | yes |

The row shows the assignee as initials with `title=display_name`, and the owning team as a pill
with its name (`task_row.html:52-53`). A person field shows the first word of `display_name`
in a row and the whole name in the pane (`field_value.html:25`). "The name shown" should mean
`display_name` in full for a person and `team.name` for a team. A first-name key would tie
people who share a first name for no reason.

The two missing columns are cheap to add. `t.start_date, t.created_at` in `_ROW_COLUMNS` give
the same LIST_QUERY plan, step for step (probe: `task` is already looked up by primary key).
They then also reach `tasks.row()` (`tasks.py:150-157`), and through it the redrawn rows.
`tasks.subtasks` already selects `t.*` (`_DETAIL`, `tasks.py:115-122`).

Custom fields (`001:193-216`, `fields.values_of` at `fields.py:400-419`) return
`{task: {field: Value}}`. A task with no value has no entry:

| Type | Column | `Value` attribute |
|---|---|---|
| text | `value_text` | `.text` (whitespace collapsed) |
| number | `value_number` REAL, always finite (`fields.py:554`) | `.number` float |
| date | `value_text` `YYYY-MM-DD` | `.text` |
| datetime | `value_text` `YYYY-MM-DDTHH:MM`, wall-clock (`_clean`) | `.text` |
| single_select | `option_id` | `.option` = `{id, label, colour}`, **no position** |
| multi_select | rows in `task_value_option` | `.options` = rows `(id, label, colour)`, already in `o.position` order (`CHOSEN_QUERY`, `fields.py:390-397`) |
| person | `user_id` | `.person` = `{id, display_name, colour}` |
| team (future) | not designed yet | team-field R9: "each value read SHALL carry the team's id, name and colour" |

An option's order is `field_option.position` (REAL, `001:181`). Archived options keep their row
and their position (`002_option_archive.sql`). `move_option` reorders over the list that
includes archived options (`fields.py:269-274`). Neither values query filters on `archived_at`,
so a held archived option still appears. Take the order from
`fields.options(conn, fid, archived=True)` (`fields.py:215-222`, `ORDER BY position`) as
`{id: rank}`. That is one small query, and `values_of` stays unchanged.

## 2. Due order, as My Tasks does it

My Tasks orders by `t.due_date IS NULL, t.due_date, t.due_time IS NULL, t.due_time, t.id`
(`tasks.py:93-94`; `TEAM_TASKS` matches, `tasks.py:114`).

- **Ascending:** earliest date first. Within a date, timed tasks come first by time, then the
  untimed ones. An untimed task reads as "end of that day". The key is
  `(due_date, due_time is None, due_time or "")`.
- **Descending:** the exact reverse of the valued tasks. The latest date comes first, and within
  a date the untimed tasks come first, then timed ones from latest to earliest. Tasks with no
  due date still come last (R3).
- **Has a value:** a date with no time has a value. Only a missing `due_date` is empty, and the
  CHECK rules out a time without a date.
- **Ties:** where My Tasks breaks ties on `t.id`, the list keeps manual order (Q2).

## 3. SQL ORDER BY or a Python sort: recommend Python

- **Plan test.** `tests/test_projects.py:410-424` asserts there is no `TEMP B-TREE` in
  LIST_QUERY. In the probe, `ORDER BY h.section_id, t.due_date IS NULL, t.due_date, h.position`
  adds `USE TEMP B-TREE FOR LAST 3 TERMS OF ORDER BY`. SQL would have to drop or fork that test.
  A Python sort leaves the query, and its test, untouched.
- **Field keys.** A field key in SQL means a per-type LEFT JOIN on `task_value`, a correlated
  subquery for the multi-select sequence, and a join on a team column that doesn't exist yet.
  In Python a field key reads the `Value`s that `values_of` already returns (two set queries),
  and a team field is one more `case` reading `.team["name"]`.
- **Case.** NOCASE folds ASCII only. In the probe, NOCASE ordered `Émile, ÉMILE` apart from
  `émile`, while `str.casefold` ties all three (and `Straße` with `STRASSE`).
- **Ties.** Python's sort is stable, so rows fetched in section and position order keep manual
  order on ties for free. The probe confirmed that `sorted(..., reverse=True)` keeps equal
  elements in their input order: `[a1, b2, c1, d2, e1]` became `b d a c e`.
- **Cost.** Sorting 400 rows by a composite key takes about 70 µs per sort in the probe.

**Sections come for free.** Sort the flat list by the key first. `list_context` then groups by
`section_id` in a single pass that keeps order (`routes/projects.py:66-70`). The API's later
stable sort by section rank (`api/read.py:133-135`) also keeps it. So the function never needs
to know about sections. Sort first and group after; sorting the groups by `(rank, key)` would
let `desc` reverse the section order. The same holds for a parent's subtasks (subtask-rows R6).

The rule for descending with empty values last:

```text
valued = [r for r in rows if key(r) is not None]
empty  = [r for r in rows if key(r) is None]       # manual order kept
valued.sort(key=key, reverse=(direction == "desc"))  # stable both ways
return valued + empty
```

## 4. Encoding, validation, stale settings

- **Keys:** `manual`, `due`, `title`, `assignee`, `team`, `start`, `created`, `completed`, and
  `field:<id>`. `field:<id>` matches the activity log's existing `field:{id}` names
  (`api/write.py:158`).
- **Direction:** `asc` or `desc`, defaulting to `asc`. It is ignored for `manual`.
- **On the wire:** two parameters, `sort` and `direction`, for both `/api/v1` and MCP
  `list_tasks`. Two parameters avoid parsing `field:12:desc`.
- **Storage:** the same two strings.
- **Validation:** `parse(conn, project_id, key, direction) -> Sort` raises
  `tasks.Invalid(f"sort: {key} isn't one of this project's sorts.")` for an unknown word, a
  non-integer id, or an id not in `{f.id for f in fields.columns(conn, project_id)}`. There is
  one message for all three, so it reads the same whether the field exists elsewhere (R13). This
  follows the precedent of `fields: {id} isn't one of this task's fields.` (`api/write.py:154`).
  `Invalid` already maps to 400 `{"error": …}` (`api/__init__.py:44-47`).
- **Stale settings.** A column goes away through `remove_column` (`routes/fields.py:165-176`,
  which deletes the `project_field` row) or through archiving the field, which `columns()`
  filters (`fields.py:312`). A stored sort is not a request, so R13 does not apply to it. Read a
  stored `field:<id>` that is no longer a column as `manual`, silently. Do this when the setting
  is read: GETs use `query_only` connections (§ Invariants 3), so no cleanup can happen on
  read. If the column comes back, the sort comes back. Clearing stale settings in the same
  transaction in `remove_column` is optional tidiness. The resolver still needs the fallback for
  archived fields.

## 5. Show completed, the completed sort, and Q5

- **Completed sort.** Completed tasks interleave with open ones in manual order (LIST_QUERY has no
  completed-last term). With "Show completed" off, every row has an empty `completed_at`, so a
  completed sort is all empty and shows the manual order. With it on, completed tasks sort by
  `completed_at` and open tasks come last in both directions. No special case is needed.
- **Q5: edits.** An edit redraws a row in place and never moves it. The checkbox swaps
  `closest .task-row` outerHTML (`check.html`). A pane edit sends the row out of band by id
  (`task_row.html:16`, `tasks/changed.html`). Field cells swap innerHTML, and a title edit has
  `hx-swap="none"`.
- **Q5: adds.** An add appends `beforeend` to the section's rows (`section.html:32`; "a new
  task at the end of its section", `routes/tasks.py:224`).
- **Q5 holds without changes.**
- **R6 trap.** Every redrawn or added row re-renders the grip from
  `may_move = … project and can_edit(project.id, "project")` (`task_row.html:13,19`). Its
  context comes from `row_context` (`routes/tasks.py:330-356`) and `add_task`
  (`routes/tasks.py:246-252`), and neither knows a sort is on. Under a sort, an editor's edited
  or new row would show a grip. Those two paths need the resolved view, or a flag the client
  sends, as `data-sortable-tasks` already does (`section.html:28`).

## 6. Tests for `tests/test_list_sort.py`

Drive them through `GET /api/v1/projects/{id}/tasks?sort=…&direction=…`, using the `bo_api` and
`bearer` helpers in `tests/test_api.py`. On base the parameter is ignored, so each test fails on
its assertion, not on an import. One page-order test reads `/p/{id}?sort=` or the stored setting,
whichever the plan gives.

Fixtures:

- `make_project`, `make_task` and `people` from `tests/test_projects.py:24-75`, and
  `sections.create`.
- Fields via `fields.create`, `add_column`, `add_option` and `set_value` in one `db.write()`,
  or `add_field`/`set_value` from `tests/test_fields.py:38-63`.
- `teams.create`.
- Stamp `created_at` and `completed_at` with an UPDATE: they have one-second resolution, so
  tasks made in one test tie.
- Make the manual order differ from creation and alphabetical order (`tasks.move`), so that
  "ties keep manual order" is actually tested.

Cases:

1. `due` asc and desc: different dates, the same date timed and untimed, and an undated task
   last in both directions.
2. `title`: mixed case and accents (`émile`, `Émile`, `zed`) sort case-insensitively, and an
   exact casefold tie keeps manual order.
3. `assignee` and `team`: by name, ignoring case. Unassigned and teamless tasks come last in
   both directions.
4. `start`, `created` and `completed` (with `completed=true`): chronological. A missing start
   comes last, and an open task comes last under `completed`.
5. Number field: `9 < 10 < 100`, numeric not text; negatives and decimals; empty last.
6. Date and datetime fields: chronological, empty last.
7. Single select: option order, not label or id order. Moving an option re-sorts it. An archived
   option still sorts at its position.
8. Multi select (Q6): `{A}`, `{A,B}`, `{A,C}`, `{B}`, and none last.
9. Person field: by `display_name` casefolded.
10. R4: two sections plus loose tasks under `due desc`. Loose tasks come first, sections keep
    their order, and no task leaves its section.
11. R5 and R6: `sort=manual`, and no sort, return the dragged order. A sorted read leaves the
    `task_home.position` values unchanged.
12. R13: `sort=bogus`, `sort=field:<a field of another project>`, `sort=field:999999` and
    `direction=up` are each 400, and the three bad-sort messages are equal. The MCP
    `list_tasks` order equals the API's.
13. Stale: a stored `field:<id>` whose column was removed reads as the manual order, with no
    error.

## Recommendation

Put the ordering in a new module, `src/cairn/db/ordering.py`, and add it to the map in
`docs/architecture.md`. It can't live in `tasks.py`, because `fields` imports `tasks`, which would
make the import circular.

```text
@dataclass(frozen=True)
class Sort:  key: str; direction: str = "asc"     # key "manual" | "due" | ... | "field:<id>"

parse(conn, project_id, key, direction) -> Sort          # raises tasks.Invalid (R13)
resolve(conn, project_id, stored: Sort | None) -> Sort  # stale field key -> Sort("manual")
ordered(conn, rows, sort, columns, values=None) -> list[Row]
    # any rows carrying _ROW_COLUMNS (+ start_date, created_at); fetches the one field's
    # values/options itself unless `values` is passed (list_context already has them)
```

Call `ordered` in `list_context` before grouping, and in `api/read.tasks_of_project` before its
section-rank sort. MCP `list_tasks` goes through the latter. Add `t.start_date, t.created_at` to
`_ROW_COLUMNS`.

| Key | Sort key (None means empty, last both ways) |
|---|---|
| due | `(due_date, due_time is None, due_time or "")`; None if no `due_date` |
| title | `title.casefold()` (never empty) |
| assignee | `assignee_name.casefold()` |
| team | `team_name.casefold()` |
| start | `start_date` (ISO text compares chronologically) |
| created | `created_at` (never empty) |
| completed | `completed_at` |
| text field | `.text.casefold()` (not in R2; recommend this) |
| number field | `.number` |
| date / datetime field | `.text` (ISO text) |
| single select | `rank[.option["id"]]` over all options, archived ones included |
| multi select | `tuple(rank[o["id"]] for o in .options)`; empty tuple means None |
| person field | `.person["display_name"].casefold()` |
| team field (team-field) | `.team["name"].casefold()` |

Desc reverses only the valued rows, using `reverse=True`. Empty rows follow in manual order.
Ties keep manual order in both directions.

Two calls are left to the plan:

- **Multi-select prefixes.** This brief recommends dictionary order, so `{A}` sorts before
  `{A,B}`. Q6 doesn't say.
- **Text fields.** They are an R1 key but R2 gives them no rule. This brief recommends sorting
  them case-insensitively, like title.
