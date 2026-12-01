# Research 03: the test harness

How to test R1 to R6 honestly: red on the base where a requirement isn't met, green after,
and not passable by a hollow build. Each mechanism is marked **probed** (run on the base tree
in a throwaway test outside the repo) or **reasoned**.

## Where things run under the TestClient (probed)

- The handler runs on an `AnyIO worker thread` (`http.threaded`); the template renders later,
  on the TestClient's `asyncio-portal-…` thread (Litestar's `Template.to_asgi_response`).
  `db.read` is per thread, so the handler and the render use different read connections.
- Jinja compiles each template with its file name as the code's file name, so a Python stack
  walked from inside a SQLite trace callback shows the templates being rendered, innermost
  first, e.g. `components/task_row.html` → `components/section.html` → `projects/list.html`.
- On the base, every statement run during render is a rights statement; nothing else touches
  SQLite during render.

## One spy for R1 and R2 (probed)

Put a trace callback on every connection: `conn.set_trace_callback(spy)` on `db._writer` and
`db._readers`, and monkeypatch `cairn.db.connect` so that per-thread readers opened later get
it too. In the callback, walk `sys._getframe()` outwards and record, per statement:

- `rights`: a frame whose `co_filename` is `cairn/db/editing.py` is on the stack. This counts
  whatever the rule runs (`can_edit`, a new batch function, the `visibility` calls it makes),
  whatever its name, from the handler or the template global's miss path. No name that exists
  only after the change is needed.
- `templates`: the `.html` frames on the stack (empty in the handler).

The callback runs synchronously in the thread that executes, so the stack is the caller's.

## R1: a count that doesn't grow (probed red on the base)

Mix: tasks alternately owned by the Program committee and by no one, every fourth with a
subtask assigned to Cy and a sub-subtask owned by the committee. Rights statements on the
base, after one warm-up request:

```text
page               viewer  N=2   N=40   non-rights statements (both N)
project list       Bo       13    127   11
My Tasks           Bo        9     93    5
team page          Cy, Bo    9     93    7
```

Recommendations:

- One test per page: render at N=2, add 38 rows of the same mix, render again; assert the
  rights counts are equal **and at least 1** (rights were decided through `cairn.db.editing`
  at all). Use an editor viewer on the project list (Ada or a team editor) so the header,
  add rows and the columns' "Edit field…" asks are in the count, and a view-only viewer on
  the team page (Cy).
- **Also assert the total statement count is equal at both N.** On the base the non-rights
  statements are already constant (table above), so this is red only through rights, and it
  closes the main hollow route: deciding rights per row through some other module (SQL in a
  route, a `visibility` call per row) escapes the `editing`-frame count but not the total.
  If a later cycle adds a legitimate per-row read the total check names it, which is what the
  GOAL's non-goal asks for (a seed).
- Remaining hollow route: a constant-cost wrong answer, or rights decided in Python from flags
  the row query already carries. R3 (answers equal the rule) and R5 (no flag tests outside
  `editing`) close those; R4 closes any visible drift.

## R2: nothing read for a row during render (probed)

Same spy. During render (non-empty `templates`), classify a statement by its innermost
template, skipping the neutral ones that both rows and the pane include (`check.html`,
`field_cell.html`, `field_value.html`): **row** if that template is `task_row.html`,
`section.html`, `projects/list.html`, `mine/list.html`, `teams/team.html` or
`fields/changed.html`; otherwise it belongs to the pane or another Q1-A template and is
allowed. Assert no row statement. Stronger and still design-neutral: assert no statement of
any kind with a row owner (base render runs nothing else, so a template global that reads
SQL outside `editing` is caught too).

Base, as Bo unless noted (`row` = row-owned rights statements during render):

```text
list (htmx), as Bo / as Ada              row 7 / row 6                    red
GET /t/<id> full (list + pane)           row 7; task_detail 6, subtask 3   red on rows
complete from=row (pane open or not)     row 4                             red
complete from=subtask, add subtask       row 4 (oob parent row); subtask 3 red
update from=pane (oob row)               row 4; team_field 2               red
add task (Ada)                           row 2                             red
link from=pane (attachments/changed)     row 1; attachments 3, changed 2   red
field value from=row (fields/changed)    fields/changed 3                  red
history restore, homes remove (mine=1)   row 0; pane only                  green on base
```

The last line is masking by the per-request answers (`http.py:189`): the pane asked
`(task, "task")` before the out-of-band row, so the row's ask was a cache hit. That's
acceptable (no statement ran for the row), and since every fragment draws the same
`task_row.html`, a row that still asks is caught by the unmasked cases. `fields/changed.html`
asks for the row's cell first and the pane's second, so send `from=row` there; whether a lone
cell counts as "a fragment that redraws a row" is the plan's call (recommended: yes).

## R3: the batch equals the rule (reasoned)

Reuse `people` and `world` from `tests/test_editing.py` (other modules already import them),
plus `make_project`, `make_editor` (user or `team=`), `make_task`, `make_team`. Matrix:

- people: Ada (admin), Cy as assignee, Bo as Program committee member, Cy as project editor
  by user on a second project, Di as editor through the Volunteers team, Bo as owner of his
  own public and private projects, and an outsider (Cy on rows where she holds nothing).
- tasks: top-level owned and unowned; a subtask assigned to Cy with a sub-subtask under it
  (inheritance two levels up); a task homed in the conference and in Bo's private project
  (invisible home for everyone but Bo); a task only in Bo's private project (invisible even to
  Ada, so every answer is False); a trashed task if the batch may be handed one.
- actions: at least `task`, `project`, `field`; better, every `Action` the batch accepts.

Assert `batch[(target, action)] == editing.can_edit(conn, person, target, action)` for every
cell, with mixed ids in one call (and duplicates, and an empty list). Import the batch inside
the test function so a missing name fails this test only, not the module. A second,
name-free variant that also passes on the base: for each viewer and list page, split the
HTML by `id="task-N"` and assert `name="title"` / `role="checkbox"` / the grip are present
exactly when `editing.can_edit` says (`edit_controls()` in `tests/test_editing.py` has the
patterns).

## R4: HTML pinned to the base (probed deterministic)

Two separate pytest runs rendering the project list (full and htmx), team page, My Tasks, a
full `/t/<id>`, the pane and a `complete` fragment, for Ada, Bo and Cy: byte-identical after
normalising the CSRF token. Sources of difference found:

- **CSRF token**: `hx-headers='{"x-csrftoken": "…"}'` in `base.html` and
  `name="_csrf_token" value="…"` from `components/csrf.html`; per client, random. Regex it to
  a constant.
- **Today**: `relative_date` and `overdue` (`cairn/web/filters.py`) and My Tasks' groups
  (`routes/mine.py` imports `today` by name). Monkeypatch both `filters.today` and
  `routes.mine.today` to a fixed date and give tasks absolute due dates around it
  (yesterday, today, tomorrow, a weekday name, same year, next year): probed, renders
  "Yesterday / Today / Tomorrow / Friday / Jul 1 / Jan 5, 2027" in every run.
- **Relative times** (`relative_time`, pane only: created, history, comments): data is made in
  the test, so they read "just now"; regex `just now|\d+ (min|h) ago` to a constant as a
  belt-and-braces measure against a slow machine.
- **Asset version** `?v=0.1.0-<digest of static/>`: stable unless `static/` or the version
  changes; normalise `\?v=[\w.-]+` so a rebase onto an unrelated static change doesn't
  break the goldens.
- Ids, colours, ordering: deterministic on a fresh database per test (users' colours are by
  count; rows order by position or id). No other randomness reaches the HTML.

Comparison: collapse whitespace runs to one space and drop whitespace between tags
(`>\s+<` to `><`), then compare strings; on failure write the normalised actual next to the
golden (`.actual.html`, gitignored, or under `.local/`) so the diff can be read.

Layout: `tests/golden/rights-before-render/<name>.html`, one per (view, viewer), e.g.
`project-list.bo.html`, `complete-from-row.bo.html`. The htmx variant of each list page for
every viewer (the list template and its header, ~17 KB each) plus one full page per list for
one viewer (the shell, ~25–40 KB); fragments are 2–9 KB. About 250 KB in all.

Capture: an env var (e.g. `CAIRN_GOLDEN=write`) makes the test write the normalised HTML and
pass; otherwise a missing golden fails with a hint. The build adds the golden test module, runs
it once with the variable on the untouched tree, and commits test and goldens together, before
any source change, so the goldens are provably the base's. Keep R1/R2/R3 out of that commit
(they are red on the base) and in a separate module, so the golden module is green there.
Fragments to capture: `add task`, `complete` from row (with and without the pane open via
`hx-current-url`) and from subtask, `update` from pane, `add subtask`, homes add and remove
with `mine=1`, history restore, trash (`remove_row`), a link from the pane, a field value from
the row; with `p` set and with `mine=1` where both apply.

## R5: a cheap guard (reasoned, patterns checked on the base)

- Templates: inside `{% … %}` tags, forbid `me.id`, `me.is_admin`, `request.user`,
  `owner_id`, `author_id`, `created_by`, and `assignee_id`/`team_id` compared with `me`.
  On the base the only hit is `components/sidebar.html:52` `{% if me.is_admin %}` (the
  `/admin` link, guarded where it lives): allowlist it by file and text. Display uses
  (`task.assignee_id` for the avatar, `team.id == detail.team_id` for `selected`) don't match.
- `src/`: outside `cairn/db/editing.py`, forbid references to `editing._…` and
  `project_editor(` (the WHERE helper), and SQL that tests `project_editor` against `:me`.
  On the base `db/projects.py` reads and writes the `project_editor` table (listing editors)
  and `db/tasks.py` has `assignee_id = :me` (My Tasks membership), both legitimate; match the
  rights shapes, not the table names. `routes/tasks.py:117,142,148` and `http.py:192` call
  `editing.can_edit` in a handler or the global: allowed, they ask the rule.
- A grep is fuzzy against a determined bypass; R1's total-statement check and R3 are what
  make a second rights path fail.

## R6: the route walk (reasoned)

`watching()` monkeypatches `editing.can_edit` and records calls from `AnyIO worker` threads
only; `require` reaches it by module-global lookup. No change is needed if `can_edit` stays a
module attribute that `require` calls, whether or not it becomes a batch of one. It breaks
(every route "never asked") only if `require` calls a batch function directly. Do not widen
the spy to the batch: a handler that builds row answers but forgot `require` would then count
as asking, and for the `ANYONE_WHO_SEES` routes nothing else would catch it. Only its
docstring ("templates ask too, but from the event loop") goes stale for rows.
`test_editing_queries_use_indexes` should gain the batch's queries (no `SCAN` of `task`,
`project`, `project_editor`, `task_home`; a `json_each` scan is fine).

## Timing (probed)

A test with the `client` fixture costs about 0.08 s setup; a list render at N=40 about
0.06–0.08 s; seven requests about 0.12 s. Estimate: R1 three tests ~0.6 s, R2 two or three
~0.5 s, R3 ~0.5 s, R4 three or four viewers at ~15 requests each ~1.5 s, R5 ~0.05 s. About
3 s added to ~35 s.
