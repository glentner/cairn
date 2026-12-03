# 00 — Digest: the decisions the three briefs settle

Read on `origin/main` (0b5510a) and on the signed-off plans of `task-dependencies` (0abd3cc) and
`list-region-refresh` (632f21d). Neither cycle is on `main`; every decision below is written
against their designs.

## Decisions

1. **The mark is a column**, `task.milestone INTEGER NOT NULL DEFAULT 0 CHECK (milestone IN (0,
   1))`, in `011_milestone.sql` after `task-dependencies`' `010`. Measured: existing rows read 0,
   the CHECK holds, toggling it leaves the search index alone (`task_fts_au`'s `WHEN`), all
   integrity checks pass. `migrate.py` needs nothing else ([01](01-store-count.md) § 1).
2. **It rides every read already made.** `t.milestone` joins `_ROW_COLUMNS`; `_DETAIL` is `t.*`,
   so the pane, its subtask lines and every API shape have it. Zero new statements
   ([01](01-store-count.md) § 2).
3. **It is written through the edit path that exists.** `tasks.clean` takes `milestone`,
   `tasks.update` stores it, `activity.task_edits` logs it in the same write; `"milestone"` joins
   `routes/tasks.py`'s `CONTENT` (so `Action.TASK` is asked) and `api/write.py`'s `_EDITABLE`. No
   new route, no new tool ([02](02-write-api-mcp.md) D1–D3, D6–D7).
4. **The count is task-dependencies' one statement, widened.** `open_blockers(conn, me, ids) ->
   dict[int, int]` becomes `blockers(conn, me, ids) -> dict[int, Blockers]`, `Blockers(done,
   total)` with an `open` property; one `IN (SELECT value FROM json_each…)` statement, no scan, no
   temp sort, 0.19 ms for 200 ids. The blocked mark and the confirm read `.open`; the milestone's
   count reads `done`/`total` ([01](01-store-count.md) § 3–4).
5. **One tick rule:** a milestone's tick is a diamond, one CSS modifier (`tick--milestone`, ~5
   lines, the `rotate` property so the existing scale animations compose), chosen by one
   conditional class where a milestone's own tick is drawn (its row, its pane, its subtask line) ([03](03-drawing.md) § 1–2).
6. **The row's count** is `span.task-row__progress` in the blocked mark's slot, either/or with
   the mark; not `.task-row__subs`'s class ([03](03-drawing.md) § 3).
7. **The pane control** is a "No | Yes" segmented pair in the pane's `<dl class="fields">`,
   posting `milestone=0|1` to `POST /t/{id}`; a viewer reads "Yes" or "No"
   ([03](03-drawing.md) § 5).
8. **Not restorable from the history** (the pane's own control undoes a mark;
   [02](02-write-api-mcp.md) D5).

## Contradictions resolved

- **The pane's count: the list or the settled answer?** [03](03-drawing.md) § 4 computes it from
  the pane's `blocked_by` list; the pane already asks `blockers(detail.id)` for its done
  button's confirm. **Use `blockers(detail.id)`:** one answer for the row, the pane and the
  confirm, so they can't disagree.
- **Rights: a by-construction `EDITABLE` tuple, or one word in `CONTENT`?**
  [02](02-write-api-mcp.md) D2 proposes deriving the content keys from `clean`. **One word in
  `CONTENT`,** pinned by a test that posts `milestone` alone as a viewer who may not change the
  task; the derivation reorders `require_changes` against `clean`'s own reads for one key.
- **Dependency entries:** [03](03-drawing.md) § 7 leaves it open. **Round, as today:** an entry names a task
  without drawing its row (a GOAL non-goal), as the adversarial review showed; a product-owner
  question at sign-off (PLAN § 5, Q-A).
