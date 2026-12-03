---
slug: task-dependencies
title: Tasks that block other tasks
kind: feature
appetite: big
status: in_progress
branch: feature/task-dependencies
base: main
current_phase: P4
last_updated: '2026-12-03'
phases:
- id: P1
  name: The relation, through /api/v1 and the MCP
  status: done
  satisfies:
  - R3
  - R4
  - R7
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 2
  verify: sh spec/task-dependencies/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_dependencies.py tests/test_mcp.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P2
  name: The pane's two lists, the add and remove controls, the history
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: sh spec/task-dependencies/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_dependency_pane.py tests/test_editing.py tests/test_row_html.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P3
  name: The row mark and the confirm, from one settled count
  status: done
  satisfies:
  - R4
  - R5
  - R6
  - R9
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 2
  verify: sh spec/task-dependencies/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_dependency_marks.py tests/test_row_rights.py tests/test_redraw.py tests/test_row_html.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P4
  name: Smoke step 20, the evidence, and the ledger
  status: done
  satisfies:
  - R1
  - R5
  - R6
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: sh spec/task-dependencies/verify/no-spec-ids.sh && grep -q 'DEPENDENCIES_PORT = 8800' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.dependencies && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 6e088a77714aa6c5ad66f042685e380c9df1037d
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Tasks that block other tasks

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/task-dependencies/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

**Before P1: the base.** This cycle builds only once `list-region-refresh` (and
`list-wide-columns` before it) is on `main` (GOAL Q4). Rebase `feature/task-dependencies` onto
that `main` first; the plan's commits carry only `spec/`, so the rebase is clean. If `redraw`,
`settle` or the 20/200 statement test landed under other names, follow them: that is a TECH
amendment, not a GOAL contradiction.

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

---

## Phase P1 — The relation, through /api/v1 and the MCP
**Satisfies:** R3, R4, R7, R8 · **Depends on:** —
**Goal:** a dependency can be added, removed and read over `/api/v1` and the MCP, under the
existing rights and visibility, with its activity row; the stored graph never holds a cycle.

- [x] `src/cairn/db/migrations/011_dependency.sql`: the table and index of PLAN § 2, with a
      header in `009`'s style (version 11, additive, what the table means, why rows outlive the
      trash).
- [x] `src/cairn/db/dependencies.py`: the module docstring states the rule (a dependency exists
      for a viewer while they can see both tasks and neither is trashed); `of_task`,
      `open_blockers`, `add`, `remove` and the `UNION` cycle walk as PLAN § 2 says. The other end
      is named `t` so `visibility.TASK_VISIBLE` is spliced unchanged; `visibility.py` is not
      edited. The refusal sentences: "“{chosen}” already waits on “{this}”." (titles cut to 60
      characters with "…") and "A task can't wait on itself."
- [x] `src/cairn/web/api/schemas.py`: `Dependency(id, title, completed)`, `NewDependency(blocked_by)`
      (`forbid_unknown_fields`); `TaskDetail.blocked_by` and `.blocking`. `shape.task_detail`
      fills them; `shape.task` doesn't.
- [x] `src/cairn/web/api/write.py`: `add_dependency` / `remove_dependency` action functions (the
      one door the API, the MCP and P2's web routes all call) in the order 404 path task
      (`live_task_or_404`) → 404 blocker (`live_task_or_404`: missing, hidden or trashed) →
      `editing.require(…, Action.TASK, "what this task waits on")` → `dependencies.add/remove`,
      all in one `db.write()`; the two routes in `ROUTES` (201 / 200, the task in full).
- [x] `src/cairn/web/mcp.py`: `add_dependency(task_id, blocked_by)` (`idempotent=True,
      as_sent=True`), `remove_dependency(task_id, blocked_by)` (`destructive=True,
      idempotent=True, as_sent=True`), both returning `_detail`; `INSTRUCTIONS` and `get_task`'s
      docstring.
- [x] Tests, red on base first: `tests/test_dependencies.py` per PLAN § 6 (P1's list), including
      the cycle through a trashed task and through a private task, 404 for hidden or trashed
      ends in the path and the body (for an editor and for a viewer who can't edit: 404, not
      403), `open_blockers` answering 0 for every id asked and nothing for a trashed subject, re-add and missing removal with no activity, trash and
      restore of either end, `list_tasks`/`my_tasks` without the keys, and `EXPLAIN QUERY PLAN`
      on `of_task`, `open_blockers` and the walk failing on any `SCAN` of `task` or `dependency`.
      `tests/test_mcp.py`: `TOOLS`, the not-found list, `test_refusals_carry_the_rule`, the two
      tools' hints. `tests/test_editing.py`: the two API routes join the walk (a seeded
      dependency so remove refuses a real row).
- [x] Docs, same commit: `docs/api.md` (two routes after the homes rows, `GET /tasks/{id}`'s
      lists, what you can change, a missing removal answers 200), `docs/mcp.md` (two tools,
      `get_task`, Rights → Changing), `docs/architecture.md` (the module), AGENTS.md § 1 (one
      bullet: the dependency rule, pointing at `cairn.db.dependencies`).
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/db/migrations/011_dependency.sql`, `src/cairn/db/dependencies.py`,
  `src/cairn/web/api/{schemas,shape,write}.py`, `src/cairn/web/mcp.py`, `tests/`, `docs/`,
  `AGENTS.md`.

## Phase P2 — The pane's two lists, the add and remove controls, the history
**Satisfies:** R1, R2, R3, R4, R7 · **Depends on:** P1
**Goal:** a person opens a task and sees what it waits on and what waits on it; an editor adds
one by its title and removes one; the page redraws; a refused cycle shows as a toast; the
history shows each change only to those who can see both tasks.

- [x] `routes/tasks.py`: `pane_context` reads `dependencies.of_task` for a live task;
      `GET /t/{id}/blockers/choices` (`search_for(kind="task", limit=9 + len(blockers))` minus
      the task and its blockers, cut to eight); `POST /t/{id}/blockers` and
      `POST /t/{id}/blockers/{bid}/remove`, each calling P1's `write.add_dependency` /
      `write.remove_dependency` with the request's actor (no second copy of the checks), `Invalid`
      through `_refuse` (400 text), success answering `redraw(request, db.read)`.
- [x] `components/task_dependencies.html`, included in `task_detail.html`: Blocked by (still
      ticks, titles opening the pane, remove buttons and the bare-input typeahead with
      `hx-sync="this:replace"` for an editor; for a view-only viewer the same entries, titles
      still opening the pane, without add or remove), Blocking (read-only); empty directions draw nothing but the
      editor's add control; nothing for a trashed task. CSS for the section; the remove button's
      44 px ring.
- [x] `activity.of_task`: the `blocked_by` visibility clause; `history._describe`: the
      `blocked_by` case and a task-title lookup on `_Names`. Not in `RESTORABLE`.
- [x] Tests, red on base first: `tests/test_dependency_pane.py` per PLAN § 6 (P2's list);
      `tests/test_editing.py`: the two web routes join the walk (form key `blocker`); goldens
      for an editor's and a viewer's pane in `tests/test_row_html.py` (their own commit).
- [x] AGENTS.md § 8: the choices route named as a second reader of `search_for`, beside the
      palette's clause. README's features: one line.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/web/routes/tasks.py`, `src/cairn/web/templates/components/`,
  `src/cairn/db/activity.py`, `src/cairn/web/history.py`, `src/cairn/web/static/css/cairn.css`,
  `tests/`, `AGENTS.md`, `README.md`.
- **Human checklist (no gate sees it):** the pane's two lists at desktop and phone width, light
  and dark; the typeahead with the phone keyboard up.

## Phase P3 — The row mark and the confirm, from one settled count
**Satisfies:** R4, R5, R6, R9 · **Depends on:** P2
**Goal:** every list's open blocked row carries the quiet mark, every web complete control asks
first while blockers are open, and both read one count answered in one statement per page.

- [x] `web/http.py`: `settle(…, tasks=…)` also stores `dependencies.open_blockers(conn,
      user.id, ids)` in the request scope; a global `open_blockers(id)` reads it, asking for one
      id when unsettled, as `can_edit` does; registered in `web/__init__.py` beside `can_edit`.
- [x] `components/task_row.html`: the mark inside `.task-row__name` after the title, when the
      task is open and the count is non-zero: `span.task-row__blocked`, `role="img"`,
      `aria-label` "Blocked by 1 open task" / "Blocked by N open tasks", the same `title`, a
      12 px inline SVG (an hourglass). CSS: `flex: none`, quiet ink.
- [x] `components/blocked_confirm.html`: when the count is non-zero, `hx-confirm` "1 open task
      still blocks this one. Complete it anyway?" / "N open tasks still block this one. Complete
      it anyway?" and `data-confirm-label="Complete anyway"`; nothing otherwise. Included by
      `check.html` and `done_button.html` when they would complete (not reopen), and by
      `task_history.html`'s Restore on a `completed` line whose restored value is done.
- [x] Tests, red on base first: `tests/test_dependency_marks.py` per PLAN § 6 (P3's list), in
      every list kind (project, subtask row under an opened parent, team, person, My Tasks), the
      pane's button, a pane subtask line and a completing history Restore; none in a trashed
      task's pane; after each of the six events (add, remove; complete, reopen, trash, restore)
      on the blocker and on the blocked task, the redraw's list equals a fresh load. `tests/test_row_rights.py`'s 2/40 test and
      `list-region-refresh`'s 20/200 test seeded with dependencies (open, done, trashed and
      hidden blockers) on drawn rows and an opened parent; both stay flat. `settle` stores an
      answer for every id (0 included). `test_row_rights.py`'s unsettled-ask watch extended to
      the `open_blockers` global and to statements from `cairn/db/dependencies.py`, in every case
      it walks. Goldens for a blocked row (their own commit).
- [x] AGENTS.md § 2: the settle sentence names the open-blocker counts beside the rights.
      `docs/architecture.md`: `settle`'s second answer.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/web/http.py`, `src/cairn/web/__init__.py` (one global; a
  high-blast-radius path: the change is the registration line alone),
  `src/cairn/web/templates/components/{task_row,check,done_button,blocked_confirm,task_history}.html`,
  `src/cairn/web/static/css/cairn.css`, `tests/`, `AGENTS.md`, `docs/architecture.md`.

## Phase P4 — Smoke step 20, the evidence, and the ledger
**Satisfies:** R1, R5, R6 · **Depends on:** P3
**Goal:** a real browser adds, removes, sees the mark, is asked before completing, and the PR
has its eight screenshots.

- [x] `tests/browser/dependencies.py`, modelled on `tests/browser/subtasks.py` (seed, one `step`
      printing `ok` lines, `main` with `--port/--shots/--headed`), and `smoke.py`'s step 20 with
      `DEPENDENCIES_PORT = 8800`. At 1440 and 375 px: add a blocker by typing its title and
      picking it; remove it; the remove button and a choice are ≥ 44 px (a `::before` ring is
      probed with `elementFromPoint` at ±21 px); a marked row is as tall as an unmarked one and
      the list doesn't scroll sideways (`no_sideways`), with a title that nearly fills the cell
      at 375 px, as an editor and as a view-only viewer; ticking a blocked task opens `#confirm`
      with the count, Cancel and Escape leave the task open, OK completes it, reopening doesn't ask;
      ticking its blocker in the same list removes the mark on the redraw; a cycle shows the
      toast (named in the console watcher's allowed refusals). Each check prints its
      precondition before its verdict.
- [x] `--shots`: the pane with both lists and a project's list with a marked row, light and
      dark × desk and phone (eight files) for the PR's `question`.
- [x] `cairn fixtures`: two or three dependencies in the made-up committee, so a development
      database shows the mark.
- [x] AGENTS.md's Commands: the step's line; the smoke's port range to 8800.
- [x] **Deferral ledger:** walk every earlier phase body and commit body since the plan's last
      commit for "do not fix here", "known limitation", "left as a follow-up", "deferred"; each
      has an `issues/{slug}.md` from the `ISSUE.md` template and a `ROADMAP.md` entry (or
      `.security/` for a sensitive one). None is expected; an unrecorded one fails this phase.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `tests/browser/`, `src/cairn/cli/fixtures.py`, `AGENTS.md`.
- **Human checklist (no gate sees it):** the eight shots: the mark's quietness beside the
  subtask count and the clip, light and dark; the confirm's wording and its red OK button (PLAN
  Q3); the feel of the typeahead on a phone; Safari, which the smoke doesn't run.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
