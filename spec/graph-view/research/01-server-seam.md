# Research 01 — The server seam

Anchors are at `origin/main` 37280ac unless they name the board's spec
(`spec/board-view/PLAN.md` § 2, `TECH.md` P1–P3, signed off 2026-12-03). Measured on a lab
database built from `tests/bench/redraw.py`'s `build()` plus dates and 150 dependencies.

## 1. Plugging into `list_context` / `project_page`

- **Reuse from the board:** `flat_rows` (the section-ordered, stably sorted top-level rows; the
  graph's node set, Q10), `layout_own` (Reset), `loose` / `sections` for sectioned lanes, and
  `board_lanes = split(flat_rows, every=True)` for grouped lanes. `board_lanes` is no longer
  the board's alone: rename it `value_lanes` when the graph lands, and compute it when the
  layout is board or graph.
- **The three-way key:** replace the bool `board` with **`drawn_as`**, one of
  `views.LAYOUTS` (`"list" | "board" | "graph"`), straight from `views.layout(view)`. Avoid
  `layout`, which the base template uses (`routes/tasks.py:246` sets
  `answer.context["layout"]`), `columns`, `rows`, `lanes` (`section.html`'s loop variable) and
  `graph`. The board's in-progress templates read `board` in three places
  (`view_control.html`'s `aria-pressed`, the default button's `hx-vals`, and the "Columns"
  label). With a string they become `drawn_as == value` and `"layout": "{{ drawn_as }}"`, so
  the switch is a loop over `LAYOUTS`.
- **The one branch:** in `templates/projects/list.html`, where the board's
  `{% if board %}…{% else %}` sits, it becomes `{% if drawn_as == "board" %}` board.html
  `{% elif drawn_as == "graph" %}` graph.html `{% else %}` the list `{% endif %}`. The
  header, "Show completed" and `data-list-url` stay shared, so `redraw` / `_draw`
  (`routes/tasks.py:220-283`) draw the graph with no change.
- **What it skips:** the subtask walk, as the board does (`opened = frozenset()` unless the
  layout is list): `tasks.beneath` then reads nothing (`db/tasks.py:194-196`), one statement
  fewer whenever the list has a row open. It still needs `fields.columns` and `values_of`
  (sort and grouping may be by a field, and the control lists them). Widths
  (`fields.widths`, 0–3 statements) and `settle(field=…)` (two statements per column on the
  lab trace) only feed the list's column header (`list.html:98`), so they *could* be skipped.
  Don't: R8 holds without it (§ 2), and one settle call for all three layouts is the design
  bar.
- **Geometry:** `project_page` (`routes/projects.py:232-247`), after `settle`, when
  `drawn_as == "graph"`, calls the pure module with the lanes, the node rows, the edges (§ 2)
  and `filters.today()` (the overdue filter's source, which tests freeze), and adds
  `timeline` to the context. That is the only Python branch.

## 2. The arrows' read, and R8

**The plain read is safe.** Every drawn id comes from `tasks.for_project` (live, homed in the
project) after `project_or_404` (visible). A task is visible when it has a home in a visible
project (`visibility.TASK_VISIBLE`), so both ends already meet `_SHOWN`
(`db/dependencies.py:36`) and need no recheck:

```python
_BETWEEN = """
SELECT d.blocker_id, d.task_id FROM dependency d
 WHERE d.task_id    IN (SELECT value FROM json_each(:ids))
   AND d.blocker_id IN (SELECT value FROM json_each(:ids))
"""


def between(conn, task_ids: Collection[int]) -> list[tuple[int, int]]:
    """(blocker, waiting) for every dependency with both ends among `task_ids`, which the
    caller drew from a visible, live read (the module's rule holds by that precondition)."""
```

It is one statement for any n. EXPLAIN QUERY PLAN at 300 ids and at 20:
`SEARCH d USING COVERING INDEX dependency_blocker (blocker_id=?)`, a bloom filter on
`task_id`, and only `json_each` scanned. The table has its PK `(task_id, blocker_id)` and
`dependency_blocker` (`migrations/011_dependency.sql:10-16`).

**But a separate read breaks R8.** A list with no field columns and no open row spends 11
statements at both 20 and 200 rows (measured). The graph would spend 12, because nothing it
skips is always there. **Fold the arrows into the blocked-count read instead.** Make
`_BLOCKERS` (`db/dependencies.py:51-58`) ungrouped:

```sql
SELECT d.task_id, d.blocker_id, t.completed_at IS NOT NULL AS done
  FROM dependency d JOIN task s ON s.id = d.task_id JOIN task t ON t.id = d.blocker_id
 WHERE d.task_id IN (SELECT value FROM json_each(:ids)) AND s.deleted_at IS NULL AND {_SHOWN}
```

`blockers()` counts in Python, and `Blockers` gains `ids: frozenset[int]` (default empty, so
`Blockers(0, 0)` still works).

- **Arrows:** `(b, t)` for each drawn `t` and each `b` in `blockers(t).ids` that is also
  drawn. That is exactly R4 (`_SHOWN` on the blocker, both ends drawn).
- **Blocked marks:** they count every visible blocker, drawn or not (Q10), from the same read.
- **Lab results:** the counts equal today's grouped counts on all 300 tasks. The plan uses
  only index searches, with no temp B-tree, so `test_milestone_counts.py:240` and
  `test_dependencies.py:323` pass unchanged. Every page keeps its statement count.

The graph then spends the list's count, minus one while rows are open. `project_page` reads
the settled answers through a small public reader in `web/http.py`, for example
`settled_blockers(request, id)`, which the `blockers` template global (`http.py:257-273`)
wraps. That small edit to `http.py` is a deviation to name in PLAN. Sort the edges before the
geometry, so the SVG is deterministic.

## 3. What a node needs

`LIST_QUERY` (`db/tasks.py:37-68`) already gives `title`, `due_date`, `due_time`,
`completed_at`, `milestone`, `assignee_name`, `section_id` and `start_date` (not drawn). The
blocked mark and the milestone's done/total come from `blockers(id)` (`task_marks.html`'s
`waits`), and the late test needs only the two drawn rows' dates and the blocker's
`completed_at`. Nothing is missing. Today is `filters.today()` (`web/filters.py:19`).

## 4. Rights

`due_date` is in `CONTENT` (`routes/tasks.py:419`), so `require_changes` (`:423-433`) asks
only `Action.TASK`. It asks `ASSIGN` only for `assignee_id` / `team_id`. `update_task`
(`:388-401`) checks visibility first (`task_or_404`), logs `activity.task_edits`, and answers
`redraw`. A tray drop sends `due_date=""`, which clears the time (`db/tasks.py:449-450`).
`project_page` settles `task=drawn` for every drawn row (`routes/projects.py:238-245`; the
board's version reads `flat_rows`), so each node's drag reads a settled `can_edit(id, "task")`.
The graph settles nothing new.

## 5. Tests the graph joins

- **`tests/test_group_view.py:651`:** the board's P3 parametrizes it by layout. Add `"graph"`:
  `views.set_own(…, "layout", "graph")`, rights ≤ the plain list's, and totals constant from 2
  to 40 rows. The lane count must read the graph's lanes, not `lanes_of`'s list markup. For R8,
  also assert graph **total** ≤ list total for the same view (the test compares rights only).
- **`tests/test_row_rights.py:238` `PAGES` / `:247`** (2 vs 40 rows): `PAGES["graph"]`, with
  `more_rows` storing the layout, giving 5 of 6 rows a date, and adding dependencies among
  the top rows so the arrows grow with n. Its `id="task-N"` count needs the nodes to carry
  `id="task-{id}"` (also needed for `markCurrent`).
- **`tests/test_redraw.py:802`** (20 vs 200): it finds a tick by `hx-post=".../complete"`, and
  nodes draw none. For `graph`, post `POST /t/{id}` with the node's next day (`TICKERS`
  becomes a per-page act), and `grow` adds top-level dependencies, one of them late.
- **`tests/test_redraw.py:427` parity walk:** add `graph-sectioned` (manual, pane open) and
  `graph-grouped` (Stage, sorted, `?completed=1`). A guard like the board's skips the row-only
  changes: title, cells, add rows and the row tick. Add:
  - "drag a node to another day", posting what the node draws;
  - "set the due date in the pane" to the same day, with `walk.same(…)`, R6's "as if edited in
    the pane";
  - into and out of the tray;
  - add and remove a blocker in the pane (`routes/tasks.py:757-781` answer `redraw`), so
    arrows come and go under parity.

  `wanted()` lists them.

## 6. The bench (`tests/bench/redraw.py`)

- **The build (both trees, same workload):** in `build()`, 5 of 6 rows get
  `due_date = start + (k*37 % 84)` days, a spread over twelve weeks from two weeks ago. About
  150 `dependencies.add(conn, Actor(ada), later, earlier)` pairs across sections; earlier→later
  keeps them acyclic, and some are late. A few top-level milestones.
- **The graph:** write the stored layout directly (`views.set_own(conn, project, ada,
  "layout", "graph")`; keys are free text, so a base tree ignores it), then measure
  `graph load` and `drag (graph)`, a `POST /t/{task}` with `due_date` alternating between two
  days. Put the layout back to `"list"` and measure `date (list)` with the same post.
- **On a tree without the graph:** detect `id="graph"` in the raw body and print `(no graph
  on this tree: drew the list)`, so the file runs on both trees. The GOAL's 37.1 ms baseline
  came from an undated workload, so rerun the base tree with the new `build()`.

## 7. Browser smoke (`tests/browser/`)

`smoke.py` holds one `stepNN()` method per step: seed fresh data, `step10.serve(data, PORT)`,
run the module's function under `redirect_stdout`, and turn its `ok` lines into the summary.
The step is registered in the `steps` list (`:1700-1716`), its port is a constant (`:80-87`),
and its docstring is extended. Each module (for example `milestones.py`) exposes `seed(data)`
and a driver `(browser, base, world, shots)`, plus a standalone `main` with
`--port`/`--shots`. The board plans `tests/browser/board.py` as step 24 on `BOARD_PORT = 8804`
(`safari-and-touch` takes 23/8803), launched via `engine.launch` once that lands; it also adds
an `AGENTS.md` § Commands line. The graph takes **step 25 / port 8805**, in
`tests/browser/graph.py`:

- its seed has dated and undated tasks, a late dependency and a milestone, with Bo as the
  view-only person;
- it switches to Graph, reloads and sees it hold, then switches back;
- it sees an arrow by its accessible name;
- it mouse-drags a node a few days, waits for exactly one `POST /t/\d+` answered 200, reloads,
  and reads the date and the pane's history line;
- it opens a node with Enter;
- Bo gets no drag;
- at 375 px it sees the note and `step10.no_sideways`;
- it takes `--shots` light and dark;
- it checks `step10.taken()`.

## Recommendations for PLAN

1. Key `drawn_as` ∈ `views.LAYOUTS`, replacing the board's `board`, and rename `board_lanes`
   to `value_lanes`. One `list.html` branch and one geometry call in `project_page`.
2. Fold the arrows into an ungrouped `_BLOCKERS`, with `Blockers.ids` and a public
   settled-blockers reader in `http.py`. Keep `between()` only as the fallback if review
   rejects touching `http.py`; it would then need a guaranteed saving that does not exist.
3. Skip the subtask walk on the graph. Keep `settle` identical to the list's.
4. Join the four statement and parity harnesses above, with an explicit graph ≤ list total
   check.
5. Extend the bench's `build()` for both trees, add a graph and drag section that degrades on
   a base tree, and rerun the base for the baseline.
6. Smoke step 25 / port 8805.

## Risks

- Rebasing onto the board renames its `board` key. Its tests and templates churn in this
  cycle's first commit.
- Changing `_BLOCKERS` touches every page's blocked marks. Equivalence holds on the lab and is
  covered by the existing count tests, but rows returned grow from blocked tasks to edges.
- `http.py` is on the board PLAN's high-blast list. The change is a read-only accessor.
- The parity walk's row-centric start (`row_control(page, row, is_title)`) needs the guard.
  Without it, every graph setup fails at the first rename.
