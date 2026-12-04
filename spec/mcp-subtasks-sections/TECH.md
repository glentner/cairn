---
slug: mcp-subtasks-sections
title: Subtasks and sections through the MCP and /api/v1
kind: feature
appetite: small
status: in_review
branch: mcp-subtasks-sections
base: main
current_phase: done
last_updated: '2026-12-04'
phases:
- id: P1
  name: Sections through one action each, on every surface
  status: done
  satisfies:
  - R3
  - R4
  - R5
  - R6
  - R7
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -p no:cacheprovider && uv run pytest -p no:cacheprovider tests/test_subtask_tools.py tests/test_section_tools.py tests/test_editing.py::test_every_write_route_asks_can_edit tests/test_mcp.py tests/test_subtask_rows.py && grep -q 'POST /tasks/{id}/subtasks' docs/api.md && grep -q 'create_task(project_id or parent_id, title,' docs/mcp.md && test -f issues/subtask-under-trashed-parent.md && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke --engine webkit && grep -q 'update_section(section_id, name?, after_id?)' docs/mcp.md && grep -q 'PATCH /sections/{id}' docs/api.md
- id: P2
  name: Subtasks through one action, on every surface; the whole gate
  status: done
  satisfies:
  - R1
  - R2
  - R7
  - R8
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -p no:cacheprovider && uv run pytest -p no:cacheprovider tests/test_subtask_tools.py tests/test_section_tools.py tests/test_editing.py::test_every_write_route_asks_can_edit tests/test_mcp.py tests/test_subtask_rows.py && grep -q 'POST /tasks/{id}/subtasks' docs/api.md && grep -q 'create_task(project_id or parent_id, title,' docs/mcp.md && test -f issues/subtask-under-trashed-parent.md && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke --engine webkit
review:
  last_reviewed_commit: 0c9b903
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Subtasks and sections through the MCP and /api/v1

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/{slug}/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
  The cycle quotes no timings, so there is no `## Times` item.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  docs a tool or route change names (`docs/api.md`, `docs/mcp.md`) change **in the same commit**.
- The smoke runs under the foreman's shared lock (`../../.local/foreman/smokelock.py`, relative to
  this worktree), alone, since sibling cycles share its ports.

---

## Phase P1 — Sections through one action each, on every surface
**Satisfies:** R3, R4, R5, R6, R7 (sections), R8 (sections) · **Depends on:** —
**Goal:** create (at the end, after a section, or first), rename, move and delete a section
through `/api/v1` and the MCP, each through the one action the web's route now calls too.

- [x] `schemas.py`: `NewSection.after_id` (`int | None | UNSET`); `SectionChanges(name,
  after_id)`, both `forbid_unknown_fields`.
- [x] `write.py`: `section_name`, `_place`, `add_section(…, after=UNSET)`, `change_section`,
  `delete_section` as PLAN § 2 says, each asking `require(PROJECT, SECTIONS)` first, inside its
  write; the module docstring names them.
- [x] `write.py` routes: `POST /projects/{id}/sections` passes `after_id`; `PATCH
  /sections/{id}` and `DELETE /sections/{id}` (`section_or_404`), in `ROUTES`.
- [x] `routes/projects.py`: `create_section`, `rename_section`, `move_section`,
  `delete_section` call the actions (handler-local `from cairn.web.api import write`), keeping
  their forgiving form reading (blank: nothing; long: cut to 120; stray or self neighbour:
  ignored) and their answers.
- [x] `mcp.py`: `create_section`, `update_section`, `delete_section` (`as_sent=True`;
  annotations per PLAN), descriptions saying who may call, how a place is named (`after_id`,
  `null` = first, left out = the end / where it is), and what each answers; `INSTRUCTIONS` names
  the three tools.
- [x] Tests: `tests/test_section_tools.py` (drafted at plan, red on base: 65 of the drafted 76
  across both files; the 11 green on base are API refusals base already answers alike, a missing
  route's "not found" or POST's blank name); `tests/test_mcp.py::TOOLS` gains the three tools;
  `test_every_write_route_asks_can_edit` gains bodies for `PATCH` and `DELETE /sections/{id}` and
  asserts it reached them.
- [x] Docs, same commit: `docs/mcp.md` (three tool rows with the literal signatures
  `create_section(project_id, name, after_id?)`, `update_section(section_id, name?, after_id?)`,
  `delete_section(section_id)`), `docs/api.md` (routes table: `` `PATCH /sections/{id}` ``,
  `` `DELETE /sections/{id}` ``, the POST row's `` `after_id` ``; a short Writing paragraph).
- **Verify:** the frontmatter's `verify:` (ruff, the suite less the subtask file, which P2 makes
  green, then the section tests and the web's section tests by name, and the two doc greps).
  `tests/test_subtask_tools.py` stays out of P1's commit.
- **Touches:** `src/cairn/web/api/{schemas,write}.py`, `src/cairn/web/routes/projects.py`,
  `src/cairn/web/mcp.py`, `docs/{api,mcp}.md`, `tests/test_{section_tools,mcp,editing}.py`.

## Phase P2 — Subtasks through one action, on every surface; the whole gate
**Satisfies:** R1, R2, R7 (subtasks), R8 (subtasks) · **Depends on:** P1
**Goal:** create a subtask through `POST /api/v1/tasks/{id}/subtasks` and
`create_task(parent_id=…)`, through the action the web's "Add subtask…" now calls too; then the
profile's whole `verify`.

- [x] `routes/tasks.py`: a `SUBTASKS` constant ("this task's subtasks"); `add_subtask` calls
  `write.add_subtask(NewTask(title=…))` after `task_or_404` (the trash isn't asked there: seeded
  as `issues/subtask-under-trashed-parent.md`, not fixed here), `Invalid` → `_refuse`.
- [x] `write.py`: `add_subtask` as PLAN § 2 says; `POST /tasks/{id}/subtasks`
  (`live_task_or_404`, 201, `shape.task_detail`), in `ROUTES`.
- [x] `mcp.py`: `create_task` takes `parent_id`, `project_id` optional, exactly one; the two
  refusals' sentences ("A subtask lives where its parent does.", "Give project_id, or parent_id
  for a subtask."); its description says how a subtask is made; `INSTRUCTIONS` says so too
  (`parent_id`).
- [x] Tests: `tests/test_subtask_tools.py` (drafted at plan); the walk gains `POST
  /tasks/{id}/subtasks`'s body and asserts it reached it.
- [x] Docs, same commit: `docs/mcp.md`'s `create_task` row reads `create_task(project_id or
  parent_id, title, …)`; `docs/api.md` gains `` `POST /tasks/{id}/subtasks` ``.
- [x] Deferral ledger: walk P1 and P2 for "not fixed here", "later", "follow-up", "deferred" and
  confirm each names a seed with a ROADMAP entry: `issues/subtask-under-trashed-parent.md`
  (filed at the rulings) and `issues/mcp-parity.md` (reparenting with item 6).
- [x] For a person, once: read the three section tools' and `create_task`'s descriptions in the
  tool list as a model would see them (no gate reads them as a whole).
- **Verify:** the frontmatter's `verify:`: ruff, the whole suite, the subtask and section tests
  by name, the doc greps, the seed's file, then both smokes, each alone under the shared lock.
- **Touches:** `src/cairn/web/api/write.py`, `src/cairn/web/routes/tasks.py`,
  `src/cairn/web/mcp.py`, `docs/{api,mcp}.md`, `tests/test_{subtask_tools,editing}.py`.
- **Amendment (2026-12-03, at P2's gate):** the browser smoke's step 13 counts the MCP's tools
  (`tests/browser/smoke.py`, 18). P1 added three and its gate runs no smoke, so P2's first run
  went red there (attempt 1, the cycle's own work); the count is now 21 and the gate was rerun
  from the start, green.
- **Amendment (2026-12-03, remediation R1 of review 1):** P1 and P2 reopened and bundled into
  one commit, since the findings land in files both phases touch. F1 (P1): the web's drop keeps
  today's two-neighbour meaning by construction, through `_dropped_after` in
  `routes/projects.py`; 16 pinned drops in `tests/test_section_tools.py`, the oracle's 14 plus
  a tie and a renumber, each also green on base's code. F2 (P1): a name with runs of spaces is
  stored folded, and one that folds to 120 is accepted. O1 (P2): an explicit `null`
  `project_id` on `POST /tasks/{id}/subtasks` is no project. P1's gate was retuned to P2's plus
  its own doc greps; one run of that combined gate on the final tree stands in for both.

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
