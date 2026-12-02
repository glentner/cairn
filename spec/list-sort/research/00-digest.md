# Research digest — list-sort

Four briefs, read on `main` @ 63cb502 with the queue's earlier branches in view:
[01 the store](01-view-store.md), [02 ordering](02-ordering.md), [03 the list's UI](03-list-ui.md),
[04 the API and the MCP](04-api-mcp.md). This page settles where they disagree; [`PLAN.md`](../PLAN.md)
is built on it.

## Decisions

1. **The store is two tables, not one** (01 § 2). `view_default` (project, key) and
   `view_personal` (project, user, key), each `STRICT, WITHOUT ROWID`, one JSON `value` per row.
   One table with a NULL user for the default can't be upserted (SQLite treats NULLs as distinct
   in `UNIQUE` and `ON CONFLICT`; probed), and a `user_id = 0` sentinel breaks the foreign key.
   The key's CHECK guards only its form, so later cycles add keys with no migration.
2. **No row means manual** (01 § 3). The migration writes no rows; a project default of manual is
   stored as no row; a person's own `"manual"` row is how they clear a sorted default (R10).
3. **One encoding everywhere** (02 § 4 against 04 § 3: 04 wins). A sort is one string:
   `manual`, or `<key>:asc` / `<key>:desc` (a bare `<key>` means ascending on the wire), keys
   `due`, `title`, `assignee`, `team`, `start`, `created`, `completed`, `field:<id>`. The store
   keeps the canonical form (`"due:asc"`, `"manual"`) as a JSON string; the activity row's before
   and after are the same strings; the web's buttons post them; `/api/v1` and `list_tasks` take
   them. Two parameters (02's `sort` + `direction`) were rejected: they double what `group`
   (section-groups) has to sit beside, and a typed `direction` brings each surface's own wording
   for a bad value.
4. **Sort in Python, after the query** (02 § 3). Python's sort is stable, so ties keep the manual
   order (Q2) for free; `str.casefold` ignores case beyond ASCII; field keys read the values
   `fields.values_of` already returns, so a team field (team-field) is one more case; LIST_QUERY
   and its EXPLAIN check stay as they are (an `ORDER BY` on due adds a temp B-tree; probed).
   Sort the flat rows first, then group by section: grouping keeps order, so sections and the
   loose block need no special case (R4).
5. **Two modules** (01 § 3 with 02's recommendation). `cairn.db.views` is the store (rows, keys,
   reset); `cairn.db.ordering` is the sort (`Sort`, `parse`, `ordered`). Neither can live in
   `tasks.py` (`fields` imports `tasks`).
6. **One error sentence** (02 § 4 against 04 § 2: 04's wording). `sort: "<as sent>" isn't one of
   this list's sorts.`, raised as `tasks.Invalid` inside `tasks_of_project` after
   `project_or_404`, checked against the project's live columns, so a missing, foreign, hidden or
   archived field reads the same. `Invalid` is already 400 on the API and the same words as a
   `ToolError` on the MCP.
7. **A stale stored sort is ignored** (01, 02, 04 agree it never errors). A stored `field:<id>`
   that is no longer a column (removed, or the field archived) is skipped, with no error and no
   write on read; the row stays, so re-adding the column brings it back. Only a request parameter
   gets the 400. The plan refines the briefs' "reads as manual": a stale own sort falls through
   to the project's default, a stale default to manual, all through one helper (PLAN, row 3).
8. **Activity key `sort`** (01 § 4 against 03's `view`: 01 wins). One project row per setting
   changed, named after the setting, as section-groups will log `group`. Nothing renders project
   rows today, so a new name breaks nothing.
9. **Drag off is drawn on the server** (03 § 2). While sorted, the list draws no
   `data-sortable-tasks` and no task grip; no Sortable is made, and section drag is untouched.
   **Redrawn rows need it too** (02 § 5, 03 § 2): `row_context` and `add_task` read the
   person's effective sort and pass `sorted`, or an edited row comes back with a grip (R6).
   The grip's slot stays (an empty span), never `display: none`.
10. **Routes answer the list as shown** (03 § 3). `POST /p/{id}/view`, `/view/reset` and
    `/view/default` redraw `#view` through `fields._list`, moved into a new `routes/views.py`
    (the plan's change: beside `project_page` it would import-cycle through `routes/tasks.py`). The URL
    carries no sort; `GET /p/{id}` reads the store, so every URL still loads by itself.
11. **The route walk and the view-only test** (03 § 4). `/view` and `/view/reset` join `ALLOWED`
    with a reason; `/view/default` stays in the walk (`editing.require`, `Action.PROJECT`) and
    the walk's form gains `sort`. `edit_controls` in `tests/test_editing.py` counts every
    non-comment `hx-post` as an edit control, so its exemption widens to the two personal view
    routes, exactly as comments are exempt; the chooser's popover id is `view-…`, not `col-…`.
12. **The smoke gets a module of its own** (03 § 5). No drag step exists today; `step10.seed`
    already has a due order that differs from the manual one. A new step on its own port,
    desktop and phone.

## Left to the plan (settled there as deviation rows)

- Text fields sort by `casefold`, like titles (R2 names no rule for them).
- A multi select whose chosen options are a prefix of another's sorts first (`{A}` before
  `{A,B}`): Q6 says "then by the next", and a task with no next option has run out first.
- A stale stored field sort reads as manual (decision 7); the GOAL doesn't say.

## Questions checkpoint

No question blocks the design. One belongs to a later cycle: list-sort's Q3 says "Reset to the
project's view drops all of their own settings", and section-groups' GOAL keeps folds out of the
reset. This cycle's store resets the settings that have a project default (sort now, group later)
and keeps per-person list state (folds, expanded rows); subtask-rows confirms that for its
expanded rows at its own plan.
