---
slug: milestones
title: 'Milestones: a task that marks the end of a stretch of work'
kind: feature
appetite: big
status: in_review
branch: feature/milestones
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: The mark, stored and set from the web, /api/v1 and the MCP, with its history
  status: done
  satisfies:
  - R1
  - R5
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: sh spec/milestones/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_milestones.py tests/test_mcp.py tests/test_editing.py tests/test_api.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P2
  name: The diamond on a milestone's row, pane and subtask line, and the pane's control
  status: done
  satisfies:
  - R1
  - R2
  - R4
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/milestones/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_milestone_rows.py tests/test_row_html.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P3
  name: The count, from the one settled blocker answer
  status: done
  satisfies:
  - R3
  - R4
  - R7
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: sh spec/milestones/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_milestone_counts.py tests/test_dependencies.py tests/test_dependency_marks.py tests/test_row_rights.py tests/test_redraw.py tests/test_row_html.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P4
  name: Smoke step 21, the evidence, and the ledger
  status: done
  satisfies:
  - R1
  - R2
  - R3
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/milestones/verify/no-spec-ids.sh && grep -q 'MILESTONES_PORT = 8801' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.milestones && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 9cbcf812e18e559b8ee749a513292ed7ca8c333b
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Milestones: a task that marks the end of a stretch of work

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/milestones/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

**Before P1: the base (GOAL Q3).** This cycle builds only once `list-region-refresh` and
`task-dependencies` are both on `main`. Rebase `feature/milestones` onto that `main` first; the
plan's commits carry only `spec/`, so the rebase is clean. If `redraw`, `settle`'s counts,
`open_blockers` (or `blockers`, PLAN Q-B), `task_dependencies.html`, `blocked_confirm.html` or
the 20/200 statement test landed under other names, follow them: that is a TECH amendment, not a
GOAL contradiction. The migration is the next number after the last one on `main` (`012`: `010_backup_copy.sql` and
`011_dependency.sql` are on `main`).

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work. Any phase touching the
  profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` → `crest` → `downhill`. A phase stuck `uphill` across builds is a raised hand.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the
  calling shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- `verify/no-spec-ids.sh` reads the index: stage new files before the gate (code-build Step 6's
  staging rule). It is red on a git error, not only on a match.
- Goldens a phase changes on purpose are rewritten with `CAIRN_GOLDEN=write uv run pytest
  tests/test_row_html.py` in a commit of their own (§ Invariants 9), before the phase's commit.
- A probe server a build step starts by hand binds 127.0.0.1:8941–8949 (this cycle's test
  ports); the smoke's step 21 binds 8801.

---

## Phase P1 — The mark, stored and set from the web, /api/v1 and the MCP, with its history
**Satisfies:** R1 (its rights and its write; the control is P2's), R5, R6 · **Depends on:** —
**Goal:** a task can be marked a milestone and unmarked from `POST /t/{id}`, `/api/v1` and the
MCP, under `Action.TASK`, with one activity row in the same write; every read says whether a
task is one.

- [x] `src/cairn/db/migrations/012_milestone.sql`: `ALTER TABLE task ADD COLUMN milestone
      INTEGER NOT NULL DEFAULT 0 CHECK (milestone IN (0, 1));` with a header in `005`'s style
      (version 12, additive, what a milestone is).
- [x] `src/cairn/db/tasks.py`: `t.milestone` in `_ROW_COLUMNS`; `clean` accepts `milestone`
      (a `bool`, or `"1"`/`"0"` from the pane → `bool`, else `Invalid("A milestone is yes or
      no.")`).
- [x] `src/cairn/db/activity.py`: `task_edits` logs a boolean column's `before` as a JSON boolean.
- [x] `src/cairn/web/routes/tasks.py`: `"milestone"` in `CONTENT`, so `require_changes` asks
      `Action.TASK`. Nothing else changes in `update_task` (it already answers `redraw`).
- [x] `src/cairn/web/history.py`: `_describe`'s `case "milestone"` ("marked it a milestone" /
      "unmarked it as a milestone"). Not in `RESTORABLE`.
- [x] `src/cairn/web/api/`: `schemas.Task.milestone: bool` after `completed_at`;
      `NewTask.milestone: bool = False`; `TaskChanges.milestone: bool | UnsetType = UNSET`;
      `shape.task` fills it; `"milestone"` in `write._EDITABLE`.
- [x] `src/cairn/web/mcp.py`: `create_task` and `update_task` gain `milestone: bool | None =
      None` through `_given`; `INSTRUCTIONS` gains one line in "The model" and "whether it is a
      milestone" in the content list; `my_tasks`' and `update_task`'s docstrings name the field.
- [x] Tests, red on base first: `tests/test_milestones.py` per PLAN § 6 (P1's list), including
      `milestone` posted **alone** by a viewer who may not change the task, on the web and the
      API: 403, database unchanged; and by the task's assignee who is not a project editor: 200
      and one activity row, on both.
- [x] Docs, same commit: `docs/api.md` (content list, task shape, `POST`/`PATCH` take
      `milestone`, `null` refused), `docs/mcp.md` (`create_task`/`update_task`, Rights →
      Changing).
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/db/migrations/012_milestone.sql`, `src/cairn/db/{tasks,activity}.py`,
  `src/cairn/web/routes/tasks.py`, `src/cairn/web/history.py`,
  `src/cairn/web/api/{schemas,shape,write}.py`, `src/cairn/web/mcp.py`, `tests/`, `docs/`.

## Phase P2 — The diamond on a milestone's row, pane and subtask line, and the pane's control
**Satisfies:** R1, R2, R4 · **Depends on:** P1
**Goal:** a milestone draws a diamond on its row in every list, in its pane and on its line in a
parent's pane, as its completion control, and
an editor marks and unmarks it from the pane; a viewer reads "Yes" or "No".

- [x] `static/css/cairn.css`: `.tick.tick--milestone` (15 px, 3 px radius, `rotate: 45deg`, the
      glyph turned back, the bloom's radius inherited; 13 px inside `.done-btn` and `.subtask`),
      per PLAN § 2.
- [x] `components/check.html`: `tick--milestone` when `milestone`; names "Mark milestone
      complete" / "Mark milestone incomplete", still "Milestone, completed" / "Milestone, not
      completed". Its two callers pass it: `task_row.html` (`milestone=task.milestone`) and
      `subtask.html` (`milestone=sub.milestone`).
- [x] `components/done_button.html`: the inner tick takes `tick--milestone` from
      `detail.milestone`; an `sr-only` " (milestone)" after the visible label, both branches.
- [x] `components/task_detail.html`: the `Milestone` row after Start, a `div.segmented
      role="radiogroup"` of "No" and "Yes" radios (`name="milestone"`, `hx-post="/t/{id}"`,
      `hx-trigger="change"`) under `may_task`, plain "Yes"/"No" otherwise.
- [x] Tests, red on base first: `tests/test_milestone_rows.py` per PLAN § 6 (P2's list): the
      diamond located inside `#task-<id> .list__task` (row asserted present first), never by a
      page-wide search, in every list kind, open and done, button and still; the pill (editor's
      and viewer's, with its `sr-only` text) and a parent's subtask line; never on an ordinary
      task or a dependency entry; the radios for an editor and the assignee, the text for a
      viewer; completing and reopening a blocker leave the milestone's completion as it was.
      Golden cases by `prepare=` for a milestone row (editor and viewer), My Tasks, a team or
      person page, a milestone's pane (editor and viewer), a parent's pane with a milestone
      subtask, and the answer to marking; the pane goldens the new row changes, rewritten in
      their own commit.
- [x] README's features: one line.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/web/static/css/cairn.css`,
  `src/cairn/web/templates/components/{check,subtask,task_row,done_button,task_detail}.html`,
  `tests/`, `README.md`.
- **Human checklist (no gate sees it):** the diamond beside the circle, open, done and still, and
  its bloom, light and dark.

## Phase P3 — The count, from the one settled blocker answer
**Satisfies:** R3, R4 (the confirm, re-read from the widened count), R7 · **Depends on:** P2
**Goal:** a milestone's row and pane show "done/total" of its visible live blockers, in place of
the blocked mark, from the one statement `settle` already makes.

- [x] `src/cairn/db/dependencies.py`: `open_blockers` becomes `blockers(conn, me, task_ids) ->
      dict[int, Blockers]`, `Blockers(done, total)` with `open`, one statement (`count(*)`,
      `count(t.completed_at)`, `IN (SELECT value FROM json_each(…))`), an answer for every id
      asked. Skip if `task-dependencies` already shipped it (PLAN Q-B).
- [x] `web/http.py` `settle`, the global in `web/__init__.py` (renamed `blockers`, the one
      line), `blocked_confirm.html` and the mark read `.open`.
- [x] `components/task_row.html`: one either/or after the title — a milestone with `total`
      draws `span.task-row__progress` ("d/t", `role="img"`, `aria-label` and `title` "d of t
      done"); any other open task with `open` draws the blocked mark. CSS: one rule.
- [x] `components/task_dependencies.html`: for a milestone with `blockers(detail.id).total`, the
      "Blocked by" heading gains `· d/t` with the same name.
- [x] Tests, red on base first: `tests/test_milestone_counts.py` per PLAN § 6 (P3's list):
      done and open blockers that are visible, hidden and trashed, exact "d/t" and names in the
      row and the pane heading; the mark on an ordinary task with the same blockers; the confirm
      at 1/2, 2/2 and hidden-only, on the row and the pane's button; a blocker in another
      project completed from its own pane, the redraw equal to a fresh load.
      `task-dependencies`' tests follow the rename and stay green; `test_row_rights.py`'s 2/40
      test and `list-region-refresh`'s 20/200 test with every fifth row a milestone (one
      visible, one hidden blocker) at both sizes, and milestone subtask rows under an opened
      parent; the unsettled-ask watch
      covers `blockers`; `blockers`' `EXPLAIN QUERY PLAN` fails on a `SCAN` other than
      `json_each` and on a temp B-tree. Goldens for a counted milestone row and pane, their own
      commit.
- [x] AGENTS.md § 2: the settle sentence names the blocker counts (`blockers`).
      `docs/architecture.md`: `settle`'s count.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/db/dependencies.py`, `src/cairn/web/http.py`, `src/cairn/web/__init__.py`
  (the global's name: a high-blast-radius path, the change is that line alone),
  `src/cairn/web/templates/components/{task_row,task_dependencies,blocked_confirm}.html`,
  `src/cairn/web/static/css/cairn.css`, `tests/`, `AGENTS.md`, `docs/architecture.md`.

## Phase P4 — Smoke step 21, the evidence, and the ledger
**Satisfies:** R1, R2, R3 · **Depends on:** P3
**Goal:** a real browser marks a task, sees the diamond and the count move, completes the
milestone through the confirm, unmarks it, and the PR has its eight screenshots.

- [x] `tests/browser/milestones.py`, modelled on `tests/browser/subtasks.py` (seed, one `step`
      printing `ok` lines, `main` with `--port/--shots/--headed`), and `smoke.py`'s step 21 with
      `MILESTONES_PORT = 8801`, per PLAN § 6 (P4's list). The diamond's ring is probed by
      `elementFromPoint` at ±21 px from its centre (its bounding box is rotated); the radios'
      labels by `bounding_box()`; `no_sideways` and `.view`'s scroll width at 375 px. The radios'
      `checked` is read after each redraw and after a reload. Each check prints its precondition
      before its verdict.
- [x] `--shots`: a project's list with a milestone between two stretches of tasks (one open with
      a count, one completed) and a milestone's pane, light and dark × desk and phone (eight
      files) for the PR's `question`.
- [x] `cairn fixtures`: one or two milestones with blockers in the made-up committee.
- [x] AGENTS.md's Commands: the step's line; the smoke's port range to 8801.
- [x] **Deferral ledger:** walk every earlier phase body and commit body since the plan's last
      commit for "do not fix here", "known limitation", "left as a follow-up", "deferred"; each
      has an `issues/{slug}.md` from the `ISSUE.md` template and a `ROADMAP.md` entry (or
      `.security/` for a sensitive one). None is expected; an unrecorded one fails this phase.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `tests/browser/`, `src/cairn/cli/fixtures.py`, `AGENTS.md`.
- **Human checklist (no gate sees it):** the eight shots: the diamond and the "3/5" beside the
  subtask count, light and dark; the "No | Yes" control on a phone; Safari, which the smoke
  doesn't run.

---

## Amendments

- **2026-12-03, build, before P1 — the base as it landed.** No rebase: `origin/main` (e00d7ed,
  carrying `list-region-refresh` #25 and `task-dependencies` #27) is merged into the branch
  (61409c8, then 4cc9ea4 for the migration's number). `task-dependencies` shipped the widened
  count itself (GOAL Q5): `dependencies.blockers(conn, user_id, task_ids) -> dict[int,
  Blockers]`, `Blockers` a frozen dataclass with `done`, `total` and `.open`; `http.settle`
  stores it; the template global is `blockers(id)`; the blocked mark (`task_row.html`) and
  `blocked_confirm.html` read `.open`; `task_dependencies.html` and the 20/200 statement test
  (`tests/test_redraw.py`) carry those names. AGENTS.md § 2 and `docs/architecture.md` already
  name `dependencies.blockers` as `settle`'s count. So P3's first item, its second, and its
  AGENTS.md and architecture lines are done on `main`; P3 reads `blockers` as it is, and
  `src/cairn/web/http.py` and `src/cairn/web/__init__.py` are not touched by this cycle.
- **2026-12-03, build, P1 — an upgrade test read the list with today's columns.**
  `tests/test_list_sort.py`'s upgrade test read a project's list through `tasks.for_project`
  on a database from before the view-settings store (version 7, then 8); `_ROW_COLUMNS` now
  names `t.milestone`, which that schema lacks. Its before-and-after reads now take the same
  rows and order with `t.*` (a test-local query), so a later column on `task` can't break
  them; the half that serves the upgraded database (page and API, after every migration) is
  unchanged. A change from the pane answers with `redraw`, a 204 when the request names no
  list or pane, so the web tests assert success rather than 200.
- **2026-12-03, build, P1 — the gate's first run was red on the plan's own research.** `ruff
  format --check .` (ruff 0.17 formats a Markdown file's Python blocks) refused a one-line
  `def` in `research/01-store-count.md`'s sketch of `Blockers`; the plan ran only
  `no-spec-ids.sh`, so nothing saw it. It is this cycle's own unlanded text, so it is
  reformatted in place (four lines, no change of meaning), recorded as P1's attempt 1, and
  the gate re-run from its first step.
- **2026-12-03, build, P3 — what was left to build.** Per the first amendment, P3's first and
  second items and its AGENTS.md and `docs/architecture.md` lines were already true on
  `main`; they are ticked as found, not rebuilt. P3 built the either/or on the row, the
  heading's count, one CSS rule, the tests, and a README word for the count. The golden
  world's `milestones` case (from P2) also waits on its own done subtask, so the counted row
  reads "1/2" beside its subtask count "1/1". The statement-count tests seed through their
  shared `waits` (every fifth row a milestone that also waits on a hidden task) and `grow`
  (the first subtask under each opened parent a milestone). The gate's first run was red on
  `ruff format --check` over that test change (this phase's own work): recorded as P3's
  attempt 1, formatted, and the gate re-run from its first step.
- **2026-12-03, build, P4 — how the gate ran, and what else moved.** The gate's own run of the
  step (`tests.browser.milestones`, 8801 by default) and of the smoke each ran under the
  shared smoke lock, since 8801 is the smoke's port. The eight screenshots were taken by
  the step alone with `--shots` on a probe port (8943), so the gate ran exactly as written.
  The README's smoke line and the smoke module's docstring name step 21 and 8801 with
  AGENTS.md's Commands, the same fact in each place. `cairn fixtures` makes the schedule a
  milestone in `waits`, apart from `fill`, so the upgrade tests that fill a database from
  before task dependencies (and so before milestones) stay as they are. The deferral ledger
  walked this cycle's own commits (first parent, from the plan's sign-off) and every phase
  body: nothing is deferred.

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
