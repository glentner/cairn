# PLAN — Settle editing rights before rendering

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

The rule gains a set form, `editing.can_edit_many`, that answers `task` for any number of ids in
one statement, and the single `can_edit` answers `task` through the same query, so the two can't
disagree. Handlers that draw task rows hand the ids they are about to draw to `http.settle`, which
puts the rule's answers in the per-request cache the template global already reads. Templates
don't change, so the HTML can't either, as long as the answers are the rule's. A first phase pins
the base (the pages' and fragments' HTML, the rule's answers over a matrix, and a check that every
answer a page uses is the rule's) before any source changes; the second makes the change. Small:
two phases, one gated edit in `editing.py` and one additive function in `http.py`.

## 2. Design

### The rule's set form (`src/cairn/db/editing.py`)

- **`can_edit_many(conn, user, targets, action) -> frozenset[int]`**: the targets `user` may
  change by `action`, arguments in `can_edit`'s order. Ids are de-duplicated and passed as one
  JSON parameter (`json_each(:ids)`); an empty set returns at once with no statement. Unknown ids
  are absent (so `False`), as today. A target `int()` accepts (`5`, `"5"`) answers as that number
  and one it refuses (`None`, `"abc"`) is never editable: SQLite's column affinity gives exactly
  those answers today, so the set form keeps them instead of turning a 403 into a 500.
- **`TASK`, one statement for any N** ([01 § 2](research/01-batched-rule.md)): the task is
  visible (`visibility.TASK_VISIBLE`), and the viewer is an admin, or edits a visible home
  (`_EDITS`), or holds it or a task above it. `_HOLDS` becomes a recursive walk up from every
  requested id at once, carrying the id it started from (`root`), so one walk serves every row.
  It keeps `UNION ALL`, as today: no change to the rule, including on data the schema never makes.
  Visibility is checked before the admin shortcut, and trashed tasks are not filtered, both as
  today.
- **Every other action** loops the single rule over the targets through a private function,
  never through the module attribute `can_edit`, so a handler's settle can never count as a
  route's ask in the route walk (a guard test checks the name). Projects (one per page) and fields
  (one per column) are bounded by the page, not by rows, so R1 holds without a set query for them.
- **`can_edit`'s `TASK` branch** answers through the same private set query with one id.
  `ASSIGN`, `RESTORE`, `TRASH`, `PROJECT`, `VISIBILITY`, `FIELD`, `COMMENT`, `COMMENT_EDIT` are
  unchanged. `require` keeps calling `can_edit` through the module attribute, which is what
  `tests/test_editing.py`'s route walk spies on (R6). A route's `task` check drops from 1–3
  statements to 1.
- The module docstring's last paragraph says templates read answers a handler settled, through
  `cairn.web.http`, for the list pages and row fragments, and ask through the global elsewhere.

### Handing answers to templates (`src/cairn/web/http.py`)

- **`settle(request, *, tasks=(), project=None, fields=()) -> None`**, beside the `can_edit`
  global. It calls `editing.can_edit_many` once per action (`task` over `tasks`, `project` over
  `[project]`, `field` over `fields`) on the handler's own reader, as `request.user`, and records
  for **every** target asked whether it is in the result, under the key the global reads
  (`(action, target)`, the action as its string value). `None` ids are skipped, so a handler can
  pass `[task_id, parent_id]` as it has them. It decides nothing itself: membership in the rule's
  answer is the only value it writes, and the cache key's literal appears in `http.py` alone (a
  guard test checks both).
- The global `can_edit` is unchanged: a settled key is a cache hit; anything else still asks the
  rule during render (the pane, comments, attachments, the project form, the picker: Q1 A).
- `src/cairn/web/__init__.py` is untouched.

### Who settles (the routes)

Each handler settles **after its write and before it returns the template**, on a read made after
the write's transaction commits, with the ids of the rows it draws, so a change that takes rights
away shows in the redrawn row ([02 § 2–3](research/02-render-path.md)):

| Handler | Settles |
|---|---|
| `routes/projects.py::project_page` (also reached from `task_view`, sections and `fields._list`) | every row id in `loose` and each section's rows; `project=project.id`; `fields=` the column ids |
| `routes/mine.py::mine_page` | every row id (top-level and subtasks) |
| `routes/teams.py::team_page` | every row id (top-level and subtasks) |
| `routes/tasks.py::add_task` | the new row; the project |
| `routes/tasks.py::_changed` (update, complete) | the row and, from a subtask, the parent row; the row's project when `row_context` kept one |
| `routes/tasks.py::add_subtask`, `add_home`, `remove_home`, `restore_value` | the oob row (and parent row) each draws; its project when kept |
| `routes/attachments.py::_answer` | the oob row of a task target; its project when kept |
| `routes/fields.py::_value_changed` | the task whose cell is redrawn |

The project kept by `row_context` (a visible home named by `p`) is the only project a row asks
about, so settling it covers the grip.

### The extension point (for `list-sort`, `section-groups`, `subtask-rows`)

**`http.settle(request, tasks=…, project=…, fields=…)`, called once per handler, is where a page
says what it will draw.** A later cycle that draws more rows adds their ids to `tasks`:
`subtask-rows` adds each expanded parent's subtask ids in `project_page` (one statement still,
and a subtask's answer is its parents' rule, through the walk); `section-groups`' per-group
add-task rows add nothing, because they read the page's `project` answer, already settled;
`list-sort` reorders the same ids. A new row fragment calls `settle` with the row it draws. The
R2 test grades by key against an allow-list of the pane's templates, not a list of row templates,
so a new row or group template that asks during render fails it without the test changing (§ 6).

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `can_edit_many`'s one `TASK` statement; `settle` per page with every row id; projects and fields per page, not per row |
| R2 | `settle` in every list-page handler and row fragment, after the write; templates read the cache |
| R3 | `can_edit` and `can_edit_many` share one private `TASK` query, graded against the base's answers pinned in P1; every answer a page uses checked against the rule after the request |
| R4 | templates and the global unchanged; goldens pinned from the base in P1 |
| R5 | answers come only from `editing`; `settle` writes only membership in its result; a guard test over templates and `src/` |
| R6 | `require` still calls `can_edit` by module attribute; `can_edit_many` and `settle` never name it; the walk unchanged |
| R7 | `AGENTS.md` § Invariants 2 rewritten: how pages get answers, and the known limitation narrowed to a new seed for the other templates |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against `AGENTS.md` § Invariants before research and again against this design.

- **§ 1 Visibility** — `can_edit_many` uses `visibility.TASK_VISIBLE` and `project_visible`, the
  same fragments `can_see_task` and `_EDITS` use; no route or template writes its own visibility.
  Invisible tasks answer `False`, as today; nothing new is served.
- **§ 2 Editing (human gate)** — one rule in one place holds more tightly than before: the set
  and single forms share one `TASK` query in `cairn.db.editing`. `require` and the route walk are
  unchanged. "Templates ask the same function" is rewritten (R7): the list pages and row
  fragments read answers their handler settled from the same rule; the other templates still ask
  through the global, and the known-limitation line points at a new seed for them. Activity rows
  are untouched.
- **§ 3 Database** — reads only, on the per-thread `query_only` readers; no temp table (refused on
  a reader, [01 § 2](research/01-batched-rule.md)); no schema change; nothing slow inside a write
  (settling runs after the write's transaction).
- **§ 4 Auth (`http.py`, human gate)** — one additive function beside the global; nothing in
  CSRF, sessions, `client_ip` or the limits changes. `web/__init__.py` untouched.
- **§ 8 Interface** — templates unchanged; every URL still loads by itself (`page()` and
  `fragment()` untouched); one set of templates for every width, pinned by the goldens.
- **§ 9 Tests** — the new tests use the per-test data directory, made-up people at
  `example.org`, and bind nothing.
- **§ Conventions** — no new module; `docs/architecture.md`'s Editing paragraph and the
  `editing.py` docstring change in the same commit as the design (point to the rule, don't
  restate it); no R#/P# ids in source or tests.
- High-blast-radius paths touched: `src/cairn/db/editing.py` and `src/cairn/web/http.py`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| R2 also covers `routes/fields.py::_value_changed`, which redraws one cell of a row, not the whole row (wider than the GOAL's list of fragments, never narrower). | The GOAL's Outcome says a row looks the same whether it came with the page or alone; the cell is drawn by `field_value.html`, the same template the row uses. | Leaving it out would keep a per-row read during render on the most frequent edit in a list, for one key's saving. |
| An edit to `src/cairn/web/http.py` (human-gated) for `settle`. | The cache key the global reads is private to `http.py`; its writer belongs beside its reader. | A helper in another module writing `request.scope["cairn.can_edit"]` needs no gated edit, but couples a private key across the gate: a rename would make R2 fail silently ([02 § 3](research/02-render-path.md)). |

Each row read against the R-IDs it touches: the first widens R2's coverage and leaves R1, R3 and
R4 as worded; the second changes no answer (R3) and no HTML (R4).

## 4. Rabbit holes (resolved)

- **A set form in a constant number of statements, with the recursive `_HOLDS`** → one statement
  with a `root`-carrying walk; ids by `json_each` (fixed SQL text, the codebase's idiom); temp
  tables refused on readers; 0 mismatches over every person × task on four seeds
  ([01](research/01-batched-rule.md)).
- **Two implementations drifting** → one private `TASK` query behind both forms
  ([01 § 3](research/01-batched-rule.md)); R3 then can't be shown by comparing them with each
  other, so it is graded against answers pinned from the base ([00](research/00-digest.md)).
- **Getting answers to shared includes without changing HTML** → the existing per-request cache,
  written by `http.settle`; `check.html`, `field_cell.html` and `field_value.html` serve the pane
  too, which rules out a context object ([02 § 3](research/02-render-path.md)).
- **Telling handler reads from render reads, on base and after** → handlers run on AnyIO worker
  threads and templates render later on the loop's thread, each with its own reader; a trace
  callback plus a stack walk (an `editing.py` frame means rights, a `.html` frame means render)
  needs no name that exists only after ([03](research/03-test-harness.md)).
- **Deterministic goldens** → two runs byte-identical once the CSRF token, the asset `?v=` and
  relative times are normalised and `today` is fixed ([03 § R4](research/03-test-harness.md)).
- **The route walk (R6)** → unchanged, provided `require` calls `can_edit` by module attribute
  and the set form never does; widening the spy would let a settle stand in for a missing
  `require` ([03 § R6](research/03-test-harness.md)).
- **Adversarial review** (one pass, appetite small; GOAL and this design only, research withheld).
  It found 2 HIGH, 4 MEDIUM, 3 LOW, all folded:
  - HIGH: R3 graded the rule's functions, never the answers a page uses, so a `settle` or handler
    that decided rights in Python passed every gate → a page-level oracle wraps the template
    global, records every answer it returns, and checks each against `editing.can_edit` on a
    fresh read after the request, for every person in the matrix on the three list pages and for
    every R2 and R4 request (green on the base, so it lands in P1); the R5 guard now also confines
    the cache key's literal to `http.py` and lets `settle` write only membership in the rule's
    result.
  - HIGH: nothing gated "settle after the write" → a golden for a write that takes the viewer's
    rights away (remove-home in My Tasks by someone who is involved, not the assignee, and edits
    only the removed home: the oob row comes back view-only); the oracle above also compares
    against the state after the request.
  - MEDIUM: R2 by statement was masked where the pane asks the row's key first → R2 grades by
    key: the keys the handler settled are snapshotted at the first template call, and any key a
    row asks that wasn't settled fails, cache hit or not.
  - MEDIUM: R2's closed list of row templates would miss later cycles' templates → inverted to an
    allow-list of the pane's templates; anything else rendering on these routes must be settled,
    and `task_row.html` on the stack makes it a row even inside the pane's out-of-band copy.
  - MEDIUM: the matrix didn't name the cells that kill plausible wrong queries → named in § 6.
  - MEDIUM: the goldens could be loosened through the test module or a leaked capture variable →
    P2's gate checks `tests/test_row_html.py` and `tests/golden/` unchanged since P1, runs with
    `CAIRN_GOLDEN` unset; the test fails on a golden no case reads; regexes are character
    classes applied before whitespace is collapsed, with a self-check that row ids and the
    view-only marks survive normalising.
  - LOW: lazily opened readers' PRAGMAs could skew R1 → the trace is attached after `connect`
    returns, and each page renders once unmeasured first; fixture dates are absolute.
  - LOW: the single-id path would change `can_edit` for `"5"` and `None` → the coercion in § 2,
    pinned in the truth table.
  - LOW: nothing enforced that the set form never calls `can_edit` → the guard test's AST check.

## 5. Risks & open questions

- **Rights that change with a write.** Settling before a write would redraw stale rights. The
  remove-home golden and the page-level oracle catch it; few routes can take the viewer's own
  rights away (only removing the home they edit, in My Tasks), so that one case carries it.
- **Goldens are a pin, not a spec.** Later cycles that change the list's HTML rewrite them on
  purpose (`CAIRN_GOLDEN=write`), in their own commit; the test module's docstring says so.
- **Suite time.** About +5 s on a ~35 s `pytest`: the research probed ~0.08 s setup per test and
  ~0.07 s per N=40 render (~3 s for R1–R5 and the goldens), and the oracle renders three pages
  for each of about eight people (~2 s more). A timing question for the maintainer, flagged, not
  decided here; the smoke is unchanged (~55 s).
- **Parent cycles** would hang the walk, exactly as `_HOLDS` does today; the schema never makes
  one. Not changed (no change to the rule).
- No open question blocks the build.

## 6. Verification strategy

Tests, in two modules, so the base pin is green on the base and the change's tests are red there.

**P1 — pin the base** (`tests/test_row_html.py`, `tests/golden/rows/`), tests only, captured once
on the untouched tree with `CAIRN_GOLDEN=write` and committed with no source change:

- **The matrix world**, shared with P2's tests, absolute dates throughout: people — an admin who
  owns nothing, an assignee who edits nothing, an owning-team member, a project editor by user and
  one by team (each also listed on a private project they don't own), the owner of a public and a
  private project, an involved person who edits one home only, an outsider. Tasks — top-level
  owned by a team and by no one; a subtask with its own assignee, different from its parent's; a
  sub-subtask held only through its grandparent, once by assignee and once by team; a task homed
  in a public project and in a private one the viewer edits but can't see; a task whose only home
  is someone else's private project, with an assignee and an owning team; a trashed task someone
  other than an admin may edit; a missing id, `"5"` and `None` as targets.
- **R4.** HTML for the project list, team page and My Tasks (htmx block for an admin, a team
  member and a view-only person; a full page for one viewer each), a full `/t/<id>` (list with
  pane), and each row fragment: add task, complete from a row (pane open and not) and from a
  subtask, update from the pane, add subtask, homes add and remove with `mine=1` (including the
  remove that takes the viewer's rights away), history restore, a link from the pane, a field
  value from a row; with `p` and with `mine=1` where both apply. Normalise only the CSRF token,
  `?v=` and relative times, each by a character-class regex before whitespace is collapsed; fix
  `today` (`filters.today`, `routes.mine.today`); check that every `id="task-N"` and the counts of
  view-only marks survive normalising; fail on a missing golden (unless `CAIRN_GOLDEN=write`) and
  on a golden no case reads; on a mismatch write the actual to `.local/`.
- **R3's pin.** For every person × target × applicable `Action`, the base's `editing.can_edit`
  answer, written to `tests/golden/rows/rights.json` by name, and a test that the live `can_edit`
  matches it.
- **The page-level oracle** (R3 and R5, green on the base). The template global is wrapped to
  record every `(action, target) → answer` it returns; after the request, each is compared with
  `editing.can_edit` on a fresh read. Run for every person on the three list pages and on every
  R4 request.

**P2 — the change** (`tests/test_row_rights.py`), red on the base where marked:

- **R1** (red on base). One spy: a trace callback on the writer and every reader, attached after
  `connect` returns, and on readers opened later (patch `cairn.db.connect`); a statement is
  *rights* when a `cairn/db/editing.py` frame is on the stack. For each list page, render once
  unmeasured, then at N = 2 and N = 40 of the same mix (owned and unowned, subtasks two deep on My
  Tasks and the team page, editable and view-only; an editor on the project list so the header,
  add rows and "Edit field…" asks count; a view-only viewer on the team page). Assert rights
  counts equal and at least 1, and total counts equal (stricter than R1: a per-row rights read
  through another module still shows; on the base non-rights statements are already constant).
- **R2** (red on base). By key: wrap the global; at its first call in a request, snapshot the keys
  the handler settled. A call is the pane's only when a pane template (`task_detail.html` and
  what it alone includes, comments, attachments, the picker, `subtask.html`, the layout and
  sidebar) is on the stack and `task_row.html` is not; every other call on these routes must ask
  a settled key. By statement too: no rights statement during render outside the pane's
  templates. Over the list pages and every row fragment P1 pins.
- **R3** (red on base by name). `can_edit_many` over the matrix's mixed ids, with duplicates, an
  empty set, `"5"` and `None`, equals `rights.json` for each action; `can_edit` still equals it.
  Imported inside the test, so the missing name fails only this test. The P1 oracle stays green.
- **R4** stays green from P1, with `tests/test_row_html.py` and `tests/golden/` unchanged since P1
  (its `verify:` checks).
- **R5** (green on base). Templates: no viewer-flag test (`me.id`, `me.is_admin`,
  `request.user`, `owner_id`, `author_id`, `created_by`, an `assignee_id`/`team_id` compared with
  `me`) inside `{% %}` tags, allowlisting `components/sidebar.html`'s `/admin` link. `src/`:
  outside `cairn/db/editing.py`, no `editing._…` and no `project_editor(` helper; the literal
  `"cairn.can_edit"` only in `http.py`; by AST, `settle` and `can_edit_many` never name
  `can_edit`, and `settle` writes only membership in `can_edit_many`'s result.
- **R6.** `test_every_write_route_asks_can_edit` unchanged in its walk and allow-lists; only the
  `watching` docstring moves. `test_editing_queries_use_indexes` swaps `_HOLDS` for the set
  query's text.
- **R7.** Text checks on `AGENTS.md` (the gate names the literals), the new seed and its ROADMAP
  entry; the orchestrator reads the wording.

The full verify (`ruff`, `pytest`, the browser smoke) runs at P2's end, since a row that looks the
same must also behave the same in Chromium.

What no gate sees: whether § Invariants 2's new wording reads plainly and agrees with
`docs/architecture.md` and the `editing.py` docstring; a human checklist item in P2.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
