# 00 — Digest: what the research decided

Three briefs: [`01-store.md`](01-store.md) (the table, the counts, the cycle walk, history),
[`02-api-mcp.md`](02-api-mcp.md) (`get_task`, the two endpoints, the two tools, the route walk,
docs) and [`03-pane-mark-confirm.md`](03-pane-mark-confirm.md) (the pane, the row mark, the
confirm, the smoke). Read against `main` at 0c56a04, `feature/list-wide-columns`, and
`refactor/list-region-refresh`'s signed-off PLAN.

## Decisions

1. **The table** is `dependency(task_id, blocker_id)`, composite key, `STRICT, WITHOUT ROWID`,
   `CHECK (task_id <> blocker_id)`, one index on `blocker_id`; migration `010_dependency.sql`.
   Shaped like `task_home` and `task_person`. No `ON DELETE`: tasks are never hard-deleted. No
   FTS triggers: nothing in it is searched (01 § 1).
2. **"A dependency exists for a viewer"** is one SQL rule, written once in
   `cairn.db.dependencies`: the other end is live and passes `TASK_VISIBLE`, the subject being
   checked at the door. `TASK_VISIBLE` is reused unchanged by naming the other end `t` in each
   query, so `visibility.py` is not edited (03 § 1; 01's `task_visible(…)` refactor is not
   needed).
3. **The count of open blockers is settled, not a row column.** *Contradiction:* 01 measured a
   correlated column on `_ROW_COLUMNS` (no scans, +0 statements); 03 proposed answering it in
   `http.settle` beside the rights (+1 fixed statement). **Settled wins:** the column needs `:me`
   threaded through `for_project`, `beneath` and `row` (about 22 call sites), a second splice into
   `_DETAIL` for the pane's subtask lines and button, and makes `/api/v1`'s list reads pay for a
   column they must not show; the settled read changes no drawer and no signature, reaches every
   place a complete control is drawn through one template global, and is the one query
   milestones widens to done/total. R9 holds: +1 statement, flat in rows.
4. **The cycle walk** is a recursive CTE with `UNION` (never `UNION ALL`: a lattice ran past
   0.5 s) over every stored row, trash and visibility ignored, so a restore can never close a
   cycle; ≤ 0.8 ms on a 20,000-edge graph. It runs inside the writer's `db.write()`, so two
   crossing adds can't both pass (01 § 4b, 02 § 4).
5. **Answers.** `/api/v1`: `POST /tasks/{id}/blocked-by` `{blocked_by}` → 201 with the task in
   full (a re-add too); `DELETE /tasks/{id}/blocked-by/{blocker_id}` → 200 (a missing one too,
   no activity). Order: path task 404 → `editing.require` 403 → blocker 404 → 400 (`Invalid`)
   for itself or a cycle. *(Changed by the adversarial review, PLAN § 7: the blocker's 404 comes
   before the rights, and the web routes call the same action functions.)* Not 409, which is `fields.Taken`'s (02 § 2–3). The web routes answer
   `redraw`; a refusal is `_refuse`'s 400 toast, titles cut to about 60 characters so the
   message stays under the toast's 240 (03 § 6).
6. **MCP:** `add_dependency(task_id, blocked_by)` (`idempotent`, `as_sent`) and
   `remove_dependency(task_id, blocked_by)` (`destructive`, `idempotent`, `as_sent`), both
   returning the task as `get_task` does; `TOOLS` in `tests/test_mcp.py` gains both (02 § 3).
7. **History:** one `activity.task` row, field `blocked_by`, `{"task": id}` before or after (the
   homes precedent), written only when a row changed. Rows about a task the viewer can't see
   are filtered in `activity.of_task`'s SQL; not in `RESTORABLE` (01 § 5).
8. **The web door is not live-only:** `task_or_404` lets a trashed task through (to its pane's
   Restore notice), so the dependency routes refuse a trashed end themselves, as `/api/v1`'s
   `live_task_or_404` does (01 § 6).
9. **The pane:** "Blocked by" (inline title typeahead + remove) and "Blocking" (read-only);
   entries show completion as a still tick, never `check.html`, so they add no complete
   controls. The typeahead is a bare input, not a form, so the morph clears it after an add.
   Choices come from `search_for(kind="task")`, minus the task and its current blockers; § 8
   names this second reader of the search (03 § 4).
10. **The mark** goes inside `.task-row__name` (a direct child of `span.list__task` would take a
    grid cell and a row), a 12 px inline SVG, no visible number; not a lock, not a chain
    (03 § 3).
11. **The confirm** is the existing soft confirm: `hx-confirm` on `check.html` and
    `done_button.html` when the settled count is non-zero. Cancel, Escape and the backdrop
    change nothing; reopening never asks (03 § 2).
12. **Smoke step 20,** `tests/browser/dependencies.py` on port 8800, modelled on
    `subtasks.py`; eight shots for the GOAL's evidence (03 § 9).

## Questions raised (carried by the design, for the sign-off)

- R6's count is the one the page drew (03 § 2): see PLAN § 5, Q1.
- A task naming itself gets its own sentence (02 § 5): PLAN § 5, Q2.
- The confirm's OK button is red (03 § 7): PLAN § 5, Q3.
