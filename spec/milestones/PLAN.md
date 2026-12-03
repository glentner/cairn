# PLAN — Milestones: a task that marks the end of a stretch of work

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/) ([`00-digest.md`](research/00-digest.md) first). Every design element
> traces to a GOAL R-ID.

## 1. Summary

A milestone is a task with one more column, `task.milestone`, set through the edit path every
task field already takes (`tasks.clean` → `tasks.update` → `activity.task_edits`), from the pane,
`/api/v1` and the MCP alike. Its look is one rule in one place, *a milestone's tick is a
diamond*: a CSS modifier its tick takes wherever its row, its pane or its line in a parent's
pane draws it. Its progress is
`task-dependencies`' one settled count, widened from "open blockers" to "done of total", so the
blocked mark, the confirm and the milestone's "3/5" read one answer. Every edit answers with
`list-region-refresh`'s `redraw`, so counts follow by construction. About +80 production lines,
no new route, tool, table or concept beyond the column. Four phases.

**Build order (GOAL Q3).** This cycle builds only once `list-region-refresh` and
`task-dependencies` are on `main`, and starts by rebasing onto that `main`. Every reference below
to `redraw`, `settle`'s counts, the `open_blockers` statement, `task_dependencies.html`,
`blocked_confirm.html` or migration `010` is to code those cycles put there.

## 2. Design

### The column (`src/cairn/db/migrations/012_milestone.sql`)

```sql
ALTER TABLE task ADD COLUMN milestone INTEGER NOT NULL DEFAULT 0 CHECK (milestone IN (0, 1));
```

With a header in `005`'s style (version 12, additive, what the column means: a task that ends a
stretch of work, whose work is what it is blocked by). No index: nothing filters or sorts by it
(non-goals). `task_fts_au` fires only on id, title or notes, so a toggle never touches the search
index (measured, [01](research/01-store-count.md) § 1). Every stored task reads 0.

### Reading it (`src/cairn/db/tasks.py`, `src/cairn/web/api/`)

- `t.milestone` joins `_ROW_COLUMNS`, which every list query and `row()` share (a project's
  list, its subtask rows, My Tasks, a team's page, a person's page). `_DETAIL` is already `t.*`,
  so the pane, its subtask lines and the API's shapes have it. Zero new statements (R7).
- `schemas.Task` gains `milestone: bool` after `completed_at` (before the defaulted fields, as
  msgspec needs); `shape.task` fills it. `get_task`, `list_tasks` and `my_tasks` carry it, in
  `/api/v1` and, through the same structs, in the MCP (R6).

### Writing it (`db/tasks.py`, `db/activity.py`, `routes/tasks.py`, `web/api/`, `web/mcp.py`)

- `tasks.clean` accepts `milestone` as a `bool` (what `/api/v1` and the MCP deliver) or `"1"`/`"0"`
  (what the pane sends) and stores a `bool`; anything else is `Invalid("A milestone is yes or no.")` (400). `tasks.update` writes it as it
  writes every cleaned key.
- **Rights (R1, Q2):** `"milestone"` joins `CONTENT` in `routes/tasks.py`, so `require_changes`
  asks `Action.TASK` (B19 as it stands) before any write that names it, on the web and in
  `/api/v1`'s `change_task`, which calls the same function. `editing.py` is not touched.
- **Activity (R5):** `activity.task_edits` logs it in the write's own transaction, with
  `via_api`, as it logs every edited column; `activity.record` already skips a write that changes
  nothing. One line in `task_edits` logs a boolean column's `before` as a JSON boolean
  (`bool(before[name])` when the new value is a `bool`), so the row reads `false → true` as
  `completed` and `trashed` do.
- **History (R5):** `history._describe` gains `case "milestone"`: "marked it a milestone" /
  "unmarked it as a milestone". Not in `RESTORABLE`: the pane's own control undoes a mark, for
  everyone who may make it ([02](research/02-write-api-mcp.md) D5).
- **API (R6):** `NewTask.milestone: bool = False`; `TaskChanges.milestone: bool | UnsetType =
  UNSET` (`completed`'s shape: absent leaves it, `null` is refused); `"milestone"` joins
  `write._EDITABLE`, so `add_task` and `change_task` set and clear it, and a create with
  `milestone: true` logs `created` then `milestone`.
- **MCP (R6, § Invariants 7):** `create_task` and `update_task` gain `milestone: bool | None =
  None`, passed through `_given`; no new tool, so the annotations stand (`update_task` is already
  `destructive`). `INSTRUCTIONS` gains one line in "The model" (a task can be a milestone; its
  work is what it is blocked by, and its progress is its blocked-by list in `get_task`); the
  field lists in `my_tasks` and `update_task`'s docstrings name it.
- **Unmarking keeps the dependencies** by construction: nothing touches `dependency`.

### The count (`src/cairn/db/dependencies.py`, `web/http.py`, `web/__init__.py`)

`task-dependencies` plans `open_blockers(conn, me, ids) -> dict[int, int]` as "the one count
behind the mark and the confirm", and says milestones widens it. It becomes:

```python
class Blockers(NamedTuple):
    done: int = 0
    total: int = 0
    @property
    def open(self) -> int: return self.total - self.done

def blockers(conn, me, task_ids) -> dict[int, Blockers]  # every id asked, Blockers() included
```

One statement, the one already planned, counting `count(*)` and `count(t.completed_at)` per
blocked id under the same rule (subject live; other end live and `TASK_VISIBLE`), over
`d.task_id IN (SELECT value FROM json_each(:tasks))`. Measured: no scan of `task` or
`dependency`, no temp sort, 0.19 ms for 200 ids, equal to a naive count on seeded visible,
hidden, trashed and done blockers ([01](research/01-store-count.md) § 3). `settle` stores it,
the template global is renamed `blockers(id)` beside `can_edit`, and the two existing readers
take `.open`: the blocked mark and `blocked_confirm.html`. Nothing else counts dependencies (R3,
R7). If `task-dependencies` is amended before it builds to ship this shape (§ 5, Q-B), this
step is already done.

### Drawing it (`templates/components/`, `static/css/cairn.css`)

- **The diamond (R2).** `.tick.tick--milestone` turns the 20 px circle into a 15 px square with
  a 3 px radius, turned by the CSS `rotate` property (which composes with the existing `transform`
  scale of `:active`, `check-fill` and the bloom), the check glyph turned back; 13 px inside the
  pane's pill and subtask lines. About 5 lines. Measured at 375 and 1280 px, light and dark: rows
  stay 52 and 40 px tall; the 44 px `::before` ring answers at ±21 px
  ([03](research/03-drawing.md) § 1). Each place a tick is drawn adds one conditional class:
  - `check.html` (every row's tick and every subtask line in a parent's pane) takes `milestone`
    from its two callers, `task_row.html` (`task.milestone`) and `subtask.html`
    (`sub.milestone`); its names become "Mark milestone complete" / "Mark milestone incomplete",
    and still, "Milestone, completed" / "Milestone, not completed";
  - `done_button.html`'s inner tick reads `detail.milestone`, and its visible label gains an
    `sr-only` " (milestone)", so the 375 px bar keeps its width;
  - `task_dependencies.html`'s entries stay round: an entry names a task without drawing its
    row, which the GOAL's non-goal keeps as today (§ 5, Q-A).
- **Completing (R4).** The diamond is `check.html`'s and `done_button.html`'s own control, so it
  posts what the circle posts and carries `blocked_confirm.html` as the circle does. No code:
  completing a blocker writes only the blocker (Q1).
- **The row's count (R3).** In `task_row.html`, task-dependencies' mark condition becomes one
  either/or inside `.task-row__name`, after the title:
  `{% set b = blockers(task.id) %}` → a milestone with `b.total` draws `<span
  class="task-row__progress" role="img" aria-label="3 of 5 done" title="3 of 5 done">3/5</span>`;
  any other open task with `b.open` draws the blocked mark; nothing else draws either. A
  completed milestone keeps its count (R3 has no condition on its own completion). One CSS rule
  (`flex: none`, 12 px, `--ink-2`, tabular numerals). Not `.task-row__subs`' class: a parent
  milestone draws both, and the subtask count keeps its hook glyph and paler ink. Measured: "12/12"
  is 34 px; with a long title at 375 px the row stays 52 px and nothing scrolls sideways.
- **The pane's count (R3).** In `task_dependencies.html`'s "Blocked by" heading, for a
  milestone with `blockers(detail.id).total`: `Blocked by <span class="faint" role="img"
  aria-label="3 of 5 done">· 3/5</span>`. It reads the answer the pane's done button already
  asks for its confirm, so the pane's count, the row's and the confirm can't disagree.
- **The pane control (R1).** A `Milestone` row in the pane's `<dl class="fields">`, after Start:
  for `may_task`, a `div.segmented role="radiogroup"` of two radios, "No" and "Yes", each
  `hx-post="/t/{id}"` on change with `name="milestone"`, answered by `redraw`; otherwise the
  plain text "Yes" or "No". About 12 lines, no CSS: `.segmented` labels are 44 px tall on a
  phone (measured 50 × 44 and 54 × 44 at 375 px). A `div`, not a `<fieldset>` (whose frame the
  browser draws).

### Docs and invariants (same commit as each change)

`docs/api.md` (the content list, the task shape, `POST`/`PATCH` take `milestone`),
`docs/mcp.md` (`create_task`/`update_task`, Rights → Changing), `docs/architecture.md` (`settle`'s
count is `blockers`), README's features (one line). AGENTS.md § 2's settle sentence names the
blocker counts as `blockers`. No new invariant: the column joins rules that already hold.

### Design fit

- **Seam:** the task's own columns and their edit path (`clean` → `update` → `task_edits`,
  `require_changes`, `_EDITABLE`, `_given`); the tick component; `task-dependencies`' one settled
  count and its row slot; `redraw`.
- **Adds:** one stored yes/no, and one drawing rule, *a milestone's tick is a diamond*. The count
  is not a new concept: it is the blocker count already settled, read as done of total.
- **Cost:** about +80 production lines under `src/` (migration 8, `clean` and `task_edits` 7,
  `_ROW_COLUMNS` 1, history 2, API schemas and shape 4, MCP 10, `blockers` +6 over
  `open_blockers`, templates 28, CSS 8), and about 10 lines of docs.
- **Case analyses:** one either/or on the row (count for a milestone, mark otherwise), which
  replaces the mark's condition rather than sitting beside it. The tick's shape is a class, not a
  branch in each caller's logic.
- **Deleted:** `open_blockers` and its `int` answer, replaced by `blockers` in place (no parallel
  count). Nothing else becomes redundant.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | the pane's `Milestone` row: "No \| Yes" radios under `may_task`, plain "Yes"/"No" otherwise; 44 px labels at 375 px; `"milestone"` in `CONTENT` → `Action.TASK`; `clean`/`update` write the one column |
| R2 | `tick--milestone` in `check.html` (rows in every list, subtask lines in a parent's pane) and `done_button.html` (its pane); milestone accessible names; row height and 375 px width measured |
| R3 | `blockers(conn, me, ids)` → `Blockers(done, total)` settled with the rights; `task-row__progress` in the mark's slot, either/or; the pane's "Blocked by · 3/5" from `blockers(detail.id)`; "3 of 5 done" |
| R4 | the diamond is the existing complete control, with `blocked_confirm.html` on `.open`; nothing writes a milestone when a blocker changes |
| R5 | `activity.task_edits` in `update_task` / `add_task` / `change_task`'s write, `via_api`, booleans; `history._describe`'s `milestone` case |
| R6 | `Task.milestone`, `NewTask`/`TaskChanges.milestone`, `_EDITABLE`, MCP `create_task`/`update_task` params; docs |
| R7 | the flag rides `_ROW_COLUMNS` (0 statements); the count is the one `blockers` statement in `settle`; `test_row_rights.py`'s 2/40 and `list-region-refresh`'s 20/200 tests seeded with milestones |

## 3. Invariant gate (AGENTS.md constitution check)

Walked from the GOAL before research and again against this draft. Touched: § 1, § 2, § 3, § 7,
§ 8, § 9, § Conventions. High-blast-radius paths touched: `src/cairn/db/migrations/` (the new
file) and `src/cairn/web/mcp.py` (two parameters, docstrings); trigger 2 fired, research
[01](research/01-store-count.md)–[03](research/03-drawing.md). Unless `task-dependencies` ships
the widened count itself (Q-B), two more: `src/cairn/web/http.py` (`settle` stores `Blockers`
where it stored an `int`) and `src/cairn/web/__init__.py` (the global's name, the one line
`task-dependencies` adds); nothing of § 4's auth, CSRF or handlers.
`visibility.py` and `editing.py` are read, not edited.

- **§ 1 Visibility** — the count reads the other end through `TASK_VISIBLE` unchanged, in the
  module that holds the dependency rule; no route writes its own. The flag is a column of a task
  the viewer already sees.
- **§ 2 Editing and activity** — marking goes through `require_changes` → `Action.TASK` before
  the write, on the web and the API (the MCP calls the API's functions); controls only where
  `can_edit` says so, plain text otherwise; one activity row in the same transaction; list pages
  read the count `settle` answered, flat in rows. The route walk needs no new route; a new test
  posts `milestone` alone as a viewer who may not change the task, on the web and the API.
- **§ 3 The database** — additive `012`; a plain `UPDATE` (never `REPLACE`); not a searched
  column; schema conventions (INTEGER 0/1 with CHECK, STRICT).
- **§ 7 The MCP** — two optional parameters on existing thin tools over `/api/v1`'s functions;
  no new tool, annotations unchanged and true.
- **§ 8 The interface** — no new page or route; 44 px targets at 375 px; the diamond and the
  count add no height and no sideways scroll; nothing by hover alone (`title` repeats the name).
- **§ 9 Tests** — made-up people only; smoke step 21 binds 127.0.0.1:8801; goldens rewritten in
  a commit of their own.
- **§ Conventions** — docs in the same commit; no spec ids in `src/` or `tests/`
  (`verify/no-spec-ids.sh`).

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `task-dependencies`' `open_blockers` is renamed and widened, not kept | R3 needs done/total from the same rule; the GOAL says "a count read from the dependencies `task-dependencies` stores", and its PLAN says milestones widens this statement | A second statement or global for done/total counts the same rows twice per page and lets the mark and the count disagree; keeping the old name for a pair misnames it |

## 4. Rabbit holes (resolved)

- **Storage form** → a column, measured with its CHECK, STRICT and the FTS trigger
  ([01](research/01-store-count.md) § 1).
- **Where the flag must be read** → `_ROW_COLUMNS` alone, `_DETAIL` is `t.*`
  ([01](research/01-store-count.md) § 2).
- **The count's statement** → the `IN (json_each)` form; the `json_each` join form double-counts
  repeated ids and sorts ([01](research/01-store-count.md) § 3).
- **A rights hole** → a key `clean` takes but `CONTENT` omits is written unchecked; `milestone`
  joins `CONTENT` and a test posts it alone ([02](research/02-write-api-mcp.md) D2).
- **A checkbox can't unmark** (an unchecked box sends nothing) → two radios that each send a value
  ([02](research/02-write-api-mcp.md) D1, [03](research/03-drawing.md) § 5).
- **The diamond's size and ring** → the `rotate` property, 15 px, ring at ±21 px; Playwright's box
  of a rotated tick is 21.2 px, so the smoke compares centres ([03](research/03-drawing.md) § 1).
- **Two counts on one row** → separate classes, glyph and ink; strict locators stay unambiguous
  ([03](research/03-drawing.md) § 3).
- **Adversarial review** → § 7.

## 5. Risks & open questions

Product-owner questions; the plan builds each recommendation, and each answer goes into the GOAL
as a clarification at this sign-off:

- **Q-A — Dependency entries.** Does a milestone in another task's Blocked by or Blocking list
  draw a (still) diamond? R2 lists rows, the pane and the subtask line; the non-goal keeps
  "anywhere else that names a task without drawing its row" as today, and an entry is such a
  place (`task-dependencies` draws it without `check.html`). **Recommendation:** no; entries
  stay round, 0 lines. A yes amends that non-goal, and costs ~3 template lines plus a column in
  `dependencies.of_task`, which also feeds `get_task`'s `blocked_by` (so the API either grows a
  field R6 didn't ask for or hides what the web shows).
- **Q-B — Ship the widened count in `task-dependencies`.** That cycle hasn't built yet.
  **Recommendation:** amend its TECH before its P1 so it builds `blockers(…) -> Blockers(done,
  total)` from the start (a naming and shape change, no behaviour change there); this cycle's P3
  then only reads it. Otherwise P3 renames ~10 mechanical sites.
- **Q-C — The count on a milestone's line in its parent's pane.** R3 names "its row and its
  pane"; R2 names that line separately. **Recommendation:** the line draws the diamond (R2) and
  no count: it is a line, narrow, and not the milestone's row.
- **Q-D — "Change nothing else" (R1) and `updated_at`.** Marking moves `updated_at`, which
  `/api/v1` returns, as every edit of a task does. **Recommendation:** read "nothing else" as no
  other property a person sets (title, dates, people, homes, completion, dependencies); the
  timestamp records that the task changed.

Other risks:

- **The rebase.** Build begins on a `main` carrying both cycles. Files shared with them:
  `task_row.html` (the mark's condition), `task_dependencies.html`, `blocked_confirm.html`,
  `dependencies.py`, `http.settle`, `web/__init__.py` (the global's name), `routes/tasks.py`
  (`update_task` answering `redraw`), `mcp.py`'s `INSTRUCTIONS`, `history._describe`, the
  goldens (regenerated, never merged), `smoke.py` (step 21 after 20). If a name landed
  differently (`redraw`, `open_blockers`, `settle`'s storage), the build follows it: a TECH
  amendment, not a GOAL contradiction.
- **The pane control's morph.** The redraw must carry `checked` onto the radios; the smoke
  re-reads them after each change and after a reload.
- **Every pane golden changes** (the new `Milestone` row): rewritten in their own commit, as
  § Invariants 9 says.
- **A forgotten caller draws a circle.** `check.html`'s `milestone` defaults falsy; it has two
  callers, both changed in P2, and goldens hold both.
- **The pane's count takes the one-id path** (`blockers(detail.id)`), inside the pane's known
  limitation (`issues/pane-rights-before-render.md`), and it is the read the done button already
  makes.

## 6. Verification strategy

- **R1 (rights), R5, R6 (P1)** — `tests/test_milestones.py`: mark and unmark over `/api/v1`
  (`PATCH`, `POST …/tasks` with `milestone: true`), the MCP (`create_task`, `update_task`) and
  the web (`POST /t/{id}` `milestone=1|0`); one `milestone` activity row each, booleans in
  before/after, the right `via_api`, none for a repeat; the history lines; `get_task`,
  `list_tasks`, `my_tasks` carry `milestone` in both doors; `milestone` alone as a viewer who may
  not change the task is 403 on the web and the API with the database unchanged, and the task's
  assignee who is not a project editor (who may change its content but not its assignments)
  marks it on the web and the API with 200 and one activity row, so `Action.TASK`, not
  `Action.ASSIGN`, is what's asked; `null` and `yes` are 400; marking leaves title, dates, people, homes, completion and dependencies as they
  were, and unmarking keeps the dependencies.
- **R1, R2, R4 (P2)** — `tests/test_milestone_rows.py`: the diamond located in the row itself
  (`#task-<id> .list__task > .tick.tick--milestone`, the row asserted present first, the task
  assigned and given a team so it shows on My Tasks, the team's and the person's page), never by
  searching the page (the pane's pill carries the class too), in each list kind (project, subtask
  row under an opened parent, team, person, My Tasks), open and done (`is-checked`), as a button
  for an editor and still for a viewer, with its name; on the pane's pill, the editor's button
  and the viewer's still pill with its `sr-only` text; on a parent's subtask line; never on an
  ordinary task or a dependency entry; the pane's radios for an editor and for the assignee (who
  may change content), "Yes"/"No" for a viewer; completing and reopening a blocker leave the
  milestone's `completed_at` as it was. Golden
  cases built with `prepare=` (not the shared matrix, so ordinary goldens stay).
- **R3, R4, R7 (P3)** — `tests/test_milestone_counts.py`: the exact "d/t" text and "d of t
  done" name, in `#task-<id>` and in the pane's heading, counting visible live blockers only,
  seeded with an open and a done visible blocker, an open and a **done** hidden one, and an open
  and a **done** trashed one (a second viewer who sees the hidden ones gets a different total);
  no count when the only blockers are hidden or trashed; with an open visible blocker, a
  milestone's row carries the count and never the blocked mark, while an ordinary task with the
  same blockers carries the mark; a completed milestone keeps its count; after unmarking, the
  row shows the mark again. The confirm (R4), on the row's diamond and the pane's done button:
  present at 1/2, absent at 2/2 (all done) and when the only open blocker is hidden. After a
  blocker **in another project** is completed from its own pane opened over the milestone's
  project list, the redraw's count equals a fresh load (the GOAL's Outcome).
  `task-dependencies`' tests, renamed to `blockers`, stay green. `blockers`' `EXPLAIN QUERY PLAN` fails on any `SCAN` but `json_each`, and
  on a temp B-tree. R7: `test_row_rights.py`'s 2/40 test and `list-region-refresh`'s 20/200 test
  stay flat with a fixed share of rows at both sizes made milestones (every fifth, each with a
  visible and a hidden blocker) and milestone subtask rows under an opened parent, so any
  per-milestone read grows with the rows; the unsettled-ask watch
  covers `blockers`.
- **R1, R2, R3 (P4)** — smoke step 21, `tests/browser/milestones.py` on 8801: at 1440 and 375
  px, mark a task from its pane ("Yes"), see the diamond on its row and pill, add two blockers,
  see "0/2", tick one in the list and see "1/2" on the redraw, tick the diamond and confirm,
  unmark ("No") and see the circle and the blocked mark back; the radios' labels and the
  diamond's ring ≥ 44 px at 375 px (ring probed by `elementFromPoint` at ±21 px from the centre);
  a milestone row with a long title, a count and a subtask count is as tall as an ordinary row,
  and neither the page nor `.view` scrolls sideways at 375 px; a view-only viewer reads "Yes".
  Each check prints its precondition before its verdict. `--shots` saves the eight images the
  GOAL's evidence names.

**What no gate sees (a human checks, in P4's body):** the diamond's look beside the circle,
checked and still, with its bloom; whether the "3/5" reads apart from the subtask count, light
and dark; the "No | Yes" control's feel on a phone; Safari, which the smoke doesn't run.

**Dry runs at plan time.** No prototype was built: `redraw`, `dependency` and `open_blockers`
exist only in two unbuilt plans, so a prototype at the GOAL commit could exercise none of R2–R4
or R7. The one drafted gate, `verify/no-spec-ids.sh` (`task-dependencies`' gate, unchanged), was
run on the base, from the root and from `spec/`: `ok`. Every other check is a test build writes,
red on base first (code-build Step 4); the last phase's full `verify` stands in for the
prototype's full-suite run.

## 7. Adversarial review

A fresh reviewer read the GOAL and the drafted design (not the research), with the two prior
cycles' plans and `origin/main`, and attacked it for missed R-IDs, leaks, rights holes, tests
that pass while broken, forgotten tick sites and simpler designs. No HIGH; nine findings, seven
folded, one declined, one taken as a recommendation change:

- **Q-A went past a non-goal** (a dependency entry names a task without drawing its row) →
  recommendation now "no"; the `of_task` column and the entry's class are dropped.
- **The rights test couldn't tell `CONTENT` from `ASSIGNMENTS`** (a plain viewer is refused
  either way) → the assignee who isn't a project editor marks it on the web and the API, and
  draws the radios.
- **The count tests could pass with a leak in "done"** → done hidden and done trashed
  blockers, exact text and names, the mark asserted on an ordinary task with the same blockers,
  the confirm at 1/2, 2/2 and hidden-only, on the row and the pane.
- **R7 seeds could hide a per-milestone read** → a fixed share of rows (every fifth) at both
  sizes, plus milestone subtask rows.
- **The diamond test could pass off the pane's pill** → located in the row, row asserted first,
  done and still variants, the viewer's still pill.
- **`http.py` missing from § 3** → named, conditional on Q-B.
- **The Outcome's cross-project tick was untested** → a blocker in another project completed
  from its own pane over the milestone's list.
- **`clean` accepted ints no caller sends** → `bool` and `"1"`/`"0"` only.
- **Declined: one `role="switch"` button instead of two radios.** Fewer markup lines, but it
  needs a 44 px rule the radios get from `.segmented` with no CSS (measured), and it reads
  differently from the viewer's "Yes"/"No". The radios' `checked` after a redraw is checked by
  the smoke (§ 5).

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
