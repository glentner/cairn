# Research digest — rights-before-render

Three briefs, run in parallel because `src/cairn/db/editing.py` is on the high-blast-radius list
(code-plan trigger 2): [01](01-batched-rule.md) the batched rule, [02](02-render-path.md) the
render path, [03](03-test-harness.md) the tests. All three probed the base tree in throwaway labs
outside the repo.

## Decisions

1. **The rule gains a set form, and the single form becomes a set of one, for `task`.**
   `editing.can_edit_many(conn, user, targets, action) -> frozenset[int]`. For `TASK` it is one
   statement for any number of ids: `json_each(:ids)`, `TASK_VISIBLE`, `_EDITS` per home, and
   `_HOLDS` rewritten as one recursive walk that carries each walk's starting id (`root`). For
   every other action it loops the single rule (bounded by columns or one project, not rows).
   `can_edit`'s `TASK` branch answers through the same private query, so the two can't drift
   (01 § 3). Probed: 1 statement at N = 2 and N = 40, against 2 and 76 per row today; 0
   mismatches over every person × task on four seeds; the whole non-browser suite green with the
   set of one swapped in; every table access in the plan is an index or primary-key search.
2. **Answers reach templates through the per-request cache the template global already reads**
   (02 § 3 (c)). Templates and the global are unchanged, so R4 holds once R3 does. A public
   writer, `http.settle(request, …)`, beside the global in `src/cairn/web/http.py`, keeps the
   cache key's reader and writer in one file. Rejected: a context object (the row's includes are
   shared with the pane, which keeps asking under Q1 A) and a second module writing the private
   scope key.
3. **Handlers settle after their write, before returning:** `project_page`, `mine_page`,
   `team_page`, and the row fragments in `routes/tasks.py` (`add_task`, `_changed`,
   `add_subtask`, `add_home`, `remove_home`, `restore_value`), `routes/attachments.py`
   (`_answer`) and `routes/fields.py` (`_value_changed`, the row's cell). The cell redraw is
   included: it costs one key and keeps a row the same alone or with the page.
4. **Counting is by stack, not by name** (03): a trace callback on every connection marks a
   statement as rights when a frame from `cairn/db/editing.py` is on the stack, and as
   render-time when a `.html` frame is. This works on the base and after, without names that
   exist only after. Handlers run on AnyIO worker threads and templates render later on the
   event loop's thread, each with its own reader; the spy covers readers opened later by
   patching `cairn.db.connect`.
5. **R1 asserts equal rights counts and equal total counts** at N = 2 and N = 40. Base: project
   list 13 → 127 rights statements, My Tasks 9 → 93, team page 9 → 93; non-rights statements
   already constant (11, 5, 7). The total check closes a per-row rights read through another
   module.
6. **R4 and R3 pin the base in a commit of their own**, before any source change: whitespace-
   normalised HTML goldens for each page and row fragment, and a truth table of the base rule's
   answers over a person × target matrix. Determinism probed across two runs once the CSRF
   token, the asset `?v=` and relative times are normalised and `today` is fixed.
7. **R6 needs no change to the walk** as long as `editing.require` calls `can_edit` through the
   module attribute, and `can_edit_many` and `http.settle` never do (so a handler's settle is
   never mistaken for the route asking).

## Contradictions resolved

- 01 recommends the single `TASK` answer be a set of one; 03 proposes R3 as "the batch equals
  `can_edit`". Together those make R3 tautological: both would share one query. Resolved: R3 is
  graded against the truth table pinned from the base's `can_edit` (decision 6), and the live
  `can_edit` is checked against the same table.
- 02 proposes a new `src/cairn/web/rights.py` for the per-page helper; 01 and the profile's
  same-commit rules make a new module cost a `docs/architecture.md` map entry. Resolved: the
  one helper, `settle`, lives in `http.py` beside the global it feeds; no new module.
- 03 suggests goldens under a cycle-named folder. Resolved: `tests/golden/rows/`, named for what
  it pins, since later cycles rewrite these goldens on purpose.

## Questions checkpoint

No question about how an R-ID reads blocks the design. One reading the design carries is
recorded as a PLAN deviation row: the cell redraw counts as a row fragment for R2 (wider than the
GOAL's list, never narrower). R1's test also holding non-rights statements constant is a test
choice, stricter than R1 and already true on the base; PLAN § 6 says so.

## Out of scope, found

No non-rights statement grows with rows (02 § 6): homes and field values are already set queries.
The per-row correlated subqueries for subtask and attachment counts grow work, not statements;
no seed.
