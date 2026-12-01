# Research 02: the render path of the list pages and row fragments

Read-only survey for the plan step. Paths are repo-relative; line numbers are at the cycle's base.

## 1. The three list pages

Rendering runs on the event loop after the handler returns (`page()` and `fragment()` only build a
`Template`; the spy in `tests/test_editing.py::watching` relies on this). The global
`http.can_edit` reads `db.read`, the *render* thread's connection, so every cache miss is a
SQLite read on the loop.

| Page | Handler(s) | Rows from |
|---|---|---|
| `projects/list.html` | `routes/projects.py::project_page` (via `project_view`, `create_section`, `delete_section`, `routes/tasks.py::task_view` direct load, `routes/fields.py::_list` for refresh/add/remove/move column) | `list_context` → `tasks.for_project` (`LIST_QUERY`, `parent_id IS NULL`) |
| `mine/list.html` | `routes/mine.py::mine_page` (via `my_tasks`, `add_to_inbox`, `task_view` with `?mine=1`) | `mine_context` → `tasks.mine` (`MY_TASKS_*`) |
| `teams/team.html` | `routes/teams.py::team_page` (inline `page()` call) | `tasks.for_team` (`TEAM_TASKS`) |

Include tree: `projects/list.html` → `components/section.html` (loose, then each section) →
`components/task_row.html` → `components/check.html`, and per column `components/field_cell.html`
→ `components/field_value.html`. `mine/list.html` and `teams/team.html` include `task_row.html`
directly with `mine=True`, so no columns. Also `empty.html`, `lock.html`, `project_clip.html`,
`person_chip.html`, none of which ask. The `pane` block includes `task_detail.html` on a direct
load with a task open; that is the pane (it keeps asking under Q1 A).

Every `can_edit` evaluated while a list renders:

| Where | Call | Times |
|---|---|---|
| `projects/list.html:14` | `(project.id, "project")` → `may_change`: View-only pill, settings, Unarchive, column menus, "+", add-section, FAB; read by `section.html` (grip, name input, delete, add-task row, `data-sortable-*`) | 1 |
| `projects/list.html:66` | `(field.id, "field")`: "Edit field…" item, editors only | per column |
| `task_row.html:12` | `(task.id, "task")` → title input vs text | per row |
| `task_row.html:13` | `(project.id, "project")`, short-circuited by `mine` | 1 (project list only; cached) |
| `check.html:4` | `(id, "task")`, the same key as row:12 | per row (cache hit) |
| `field_cell.html:6`, `field_value.html:8` | `(task_id, "task")`, the same key | per row × column (cache hits) |

So the distinct targets are: one PROJECT, one FIELD per column, one TASK per row. Today a TASK
answer costs 1 to 3 statements (`can_see_task`, then `_EDITS_A_HOME`, then `_HOLDS`), so a list
of N rows spends roughly N to 3N statements, on the loop. R5: no list or row template tests an
assignee, team, owner or admin flag for a control (only `sidebar.html` tests `me.is_admin`, for
the Admin link, which is navigation, not an edit control).

## 2. Fragments that redraw a row

`task_row.html` is drawn by `section.html:29`, `mine/list.html:49`, `teams/team.html:38`,
`tasks/changed.html:3,7,8`, `attachments/changed.html:5`, `components/task_detail.html:136`, and
`routes/tasks.py:247`. Row requests carry `p` from the `.list`'s `hx-vals` and `mine` from the
row's, and `routes/tasks.py::row_context` turns `p` into `project` only when it names a visible
home.

| Route | Handler | Row(s) drawn | Row keys | Pane or other asks that stay |
|---|---|---|---|---|
| POST `/p/{id}/tasks` | `tasks.add_task` | the new row (bare `task_row.html`) | TASK new id, PROJECT id | none |
| POST `/t/{id}` | `update_task` → `_changed` | `oob_row` when from pane and in a list | TASK id, PROJECT p | `assignee_note`, `team_field` (assign) |
| POST `/t/{id}/complete` | `complete_task` → `_changed` | `main="row"`; `oob_row` from pane; `oob_parent_row` from a subtask | TASK id and parent id, PROJECT p | `subtask.html`'s check (same TASK key), `done_button`, `detail_title` |
| POST `/t/{id}/subtasks` | `add_subtask` | `oob_parent_row` (parent is top-level) | TASK parent, PROJECT p | the new subtask's check (TASK sub id) |
| POST `/t/{id}/homes`, `/homes/{p}/remove` | `add_home`, `remove_home` | `oob_row` in My Tasks only | TASK id | the whole pane (task, assign, trash, restore, comment, `task_homes` project per home) |
| POST `/t/{id}/history/{a}/restore` | `restore_value` | `oob_row` when in a list | TASK id, PROJECT p | the whole pane |
| POST `/t/{id}/links`, `/t/{id}/attachments` (upload), `/a/{id}/trash`, `/a/{id}/restore` | `attachments._answer` | `oob_row` when from pane and in a list | TASK id, PROJECT p | `attachments.html` (`may_attach`), `changed.html:4` restore, history |
| POST `/t/{id}/fields/{f}`, `/toggle` | `fields._value_changed` | not a row: the row's **cell** (`field_value.html`, `where="row"`) | TASK id | the picker (`fields/picker.html:50`, field) |

Not row redraws: `trash_task` (an oob delete only), `restore_task` (pane only), `move_task` and
`move_section` (204), `rename_section` (no body), `attachments.rename` (`renamed.html`). The
full-list redraws (sections, columns, Inbox quick-add) go through `project_page` and `mine_page`.
The cell redraw is borderline; settling it costs one key and keeps "a row looks the same alone".
I recommend including it. In every row fragment the pane's TASK ask is the same key as the row's,
so settling the row also settles that ask.

## 3. How answers reach the templates

**(a) Pre-fill the per-request cache the global already reads.** Templates are unchanged, so R4
holds by construction once R3 does. The handler writes `request.scope["cairn.can_edit"][(action,
id)]` after its write and before returning. (`Action` is a `StrEnum`, so `Action.TASK` and `"task"`
are equal keys with equal hashes.) A helper outside `http.py` *can* do this today with no edit,
but only by hard-coding the private key and its tuple shape in a second module. If `http.py` ever
renames the key, R2 breaks silently. *Miss:* silent; the global falls through to SQLite and the
HTML is still right.

**(b) An answers object in the context** (`rights.task(id)`), read by the row templates instead
of the global. `check.html`, `field_cell.html` and `field_value.html` are shared with the pane
(`subtask.html`, `task_fields.html`, `fields/changed.html` pane branch). So either every pane
context also passes the object, which goes beyond Q1 A, or those templates branch on
`rights is defined`, which is a silent fallback anyway. Every handler that draws a row must put
the object in the context (includes inherit it). That is the same nine sites as (a), plus template
edits that put R4 at risk. *Miss:* the env uses Jinja's default `Undefined`, so attribute access
on a missing object raises (loud). A missing id inside the object is loud or silent as designed.

**(c) Hybrid (recommended): (a)'s mechanism behind a public writer.** Templates and the global
stay as they are. A rule-side batch answers the targets, and one writer puts the answers in the
cache:

```text
src/cairn/db/editing.py      answers(conn, user, targets) -> {(Action, id): bool}   [brief 01; gated]
src/cairn/web/http.py        + settle(request, answers): request.scope.setdefault("cairn.can_edit", {}).update(answers)
                               (additive, ~6 lines beside can_edit; can_edit itself unchanged)
src/cairn/web/rights.py      new: settle_rows(request, conn, task_ids, *, project_id=None, field_ids=())
                               builds TASK/PROJECT/FIELD targets, calls editing.answers, then http.settle
routes/projects.py           project_page: settle_rows(rows' ids, project.id, column ids)
routes/mine.py               mine_page: settle_rows(rows' ids)
routes/teams.py              team_page: settle_rows(rows' ids)
routes/tasks.py              add_task, _changed, add_subtask, add_home, remove_home, restore_value
routes/attachments.py        _answer (task target from the pane)
routes/fields.py             _value_changed
```

`web/__init__.py` is untouched. The `http.py` edit is the only gated change. It keeps the key
and both its reader and its writer in one file. The no-edit variant puts `settle` in `rights.py`
with the literal key, plus a test that settles a sentinel and asserts the global returns it
without calling `editing.can_edit`. It works, but it leaves a private key coupled across the
human gate. Settle **after** the write, so that a reassignment shows its new rights in the oob
row. Never feed it a `require` result from before the write.

**Detecting a miss** (works for (a) and (c)): invert `watching`. Spy on `editing.can_edit` and
record `(action, target)` for calls made off AnyIO worker threads, which means during render.
These calls are exactly cache misses. Then assert:

- For each list page with no pane open: nothing was recorded.
- For each row fragment: no `("task", row id)` or `("project", p)` was recorded. The pane's other
  actions may appear.

For R1, count the statements the batch spends: set a trace callback on the worker's `db.read`
(`db._readers` lists every reader) for N=2 vs N=40.

R6 interaction: the route walk's `assert asked` would also be satisfied by a settle call that
goes through `editing.can_edit`. It isn't weakened in practice, because the walk also asserts
403 and an unchanged snapshot, and a batch `answers` isn't seen by the spy.

## 4. Subtasks as rows today

- **Project list:** no. `LIST_QUERY` filters `t.parent_id IS NULL`.
- **My Tasks:** yes. `MY_TASKS_*` has no parent filter. `task_row.html:39` shows "in
  {parent_title}", and `_changed` treats `mine` as in-list for subtasks.
- **Team page:** yes, any subtask whose own `team_id` is the team (`TEAM_TASKS`).

A subtask's TASK answer comes through `_HOLDS`' walk up its parents, so R1's mix is testable on
My Tasks and the team page today. The id set is the `id` column of the rows `for_project`,
`mine` and `for_team` return (on the project list, flatten `loose` plus each group). For
fragments, the ids are the ones the handler already passes to `tasks.row`.

## 5. Extension point

`rights.settle_rows(request, conn, task_ids, project_id=..., field_ids=...)`, called once per
handler. The handler builds `task_ids` from the rows it draws:

- **`subtask-rows`** extends the ids `project_page` collects, adding each expanded parent's
  subtask ids. Their answers come from the same batch and inherit through `_HOLDS`.
- **`section-groups`**' per-group add-task rows need no new ids. They read the page's PROJECT
  answer, already settled via `project_id`, through `may_change` or `can_edit(project.id,
  "project")`.
- **`list-sort`** reorders the same ids.

A shared `row_ids(context)` helper beside `list_context` would keep page and fragments collecting
ids the same way.

## 6. Per-row non-rights reads (out of scope; for a seed)

The statement count is already constant. `visible_homes_of` and `fields.values_of` are set
queries over `json_each`, and `columns` is one query. The work still grows per row inside one
statement: `_ROW_COLUMNS`' three correlated subqueries (`subtask_count`, `subtask_done`,
`attachment_count`). That is cost per row, not statements, so it is worth a seed line only if
subtask rows multiply it.
