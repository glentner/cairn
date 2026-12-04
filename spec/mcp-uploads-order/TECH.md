---
slug: mcp-uploads-order
title: File uploads and a task's place in its section, through the MCP and /api/v1
kind: feature
appetite: small
status: in_review
branch: mcp-uploads-order
base: main
current_phase: P2
last_updated: '2026-12-04'
phases:
- id: P1
  name: A task's place through one function, on every surface
  status: done
  satisfies:
  - R4
  - R5
  - R6
  - R7
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -p no:cacheprovider && uv run pytest -p no:cacheprovider tests/test_task_place_tools.py && sh spec/mcp-uploads-order/verify/web_drops.sh && grep -q 'after_id?, before_id?' docs/mcp.md && grep -q 'before_id' docs/api.md && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke
- id: P2
  name: Uploads through the MCP, one function with multipart; the whole gate
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R6
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -p no:cacheprovider && uv run pytest -p no:cacheprovider tests/test_upload_tools.py tests/test_task_place_tools.py && sh spec/mcp-uploads-order/verify/web_drops.sh && grep -q 'upload_file(name, task_id or project_id, content_base64 or text)' docs/mcp.md && grep -q 'after_id?, before_id?' docs/mcp.md && grep -q 'upload_file' docs/api.md && grep -q 'An upload through the MCP' AGENTS.md && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke --engine webkit
review:
  last_reviewed_commit: 56e4876
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — File uploads and a task's place in its section, through the MCP and /api/v1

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
- A tool or route change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`):
  `docs/api.md` and `docs/mcp.md` change **in the same commit**; § 6's amendment is a design
  change and lands with it.
- The smoke runs under the foreman's shared lock (`../../.local/foreman/smokelock.py`, relative to
  this worktree), alone, since sibling cycles share its ports. Each phase changes the MCP's tool
  list, so each phase's gate runs the smoke (step 13).
- The drafted tests wait in `.local/mcp-uploads-order/drafts/` (gitignored); each phase moves its
  file into `tests/`.

---

## Phase P1 — A task's place through one function, on every surface
**Satisfies:** R4, R5, R6 (the drop), R7 (place) · **Depends on:** —
**Goal:** put a task first, last, or right before or after another through `PATCH
/api/v1/tasks/{id}` and `update_task`, through the one function the web's drop now calls too;
the web's drop leaves the same rows as base.

- [x] `db/tasks.py`: `section_order(conn, project_id, section_id)`.
- [x] `routes/tasks.py`: `TASK_ORDER`; `move_task` keeps its checks and their order, then calls
  `write.place_task` with the page's pair in one write; `Invalid` → `_refuse`.
- [x] `schemas.py`: `TaskChanges.after_id`, `TaskChanges.before_id`.
- [x] `write.py`: `place_task`; `_move` rewritten as PLAN § 2 steps 1–9; `change_task`'s
  `project_id`-alone sentence names `after_id` and `before_id` too (its prefix, which
  `tests/test_api.py` matches, unchanged).
- [x] `mcp.py`: `update_task`'s `after_id` and `before_id` (`Raw`, `MISSING` default,
  `as_sent`), descriptions; `INSTRUCTIONS`.
- [x] Measure: `after_id` as a digit string through `PATCH` and through `update_task`; make the
  MCP answer as the API does, and pin it in the test file.
- [x] Tests: `tests/test_task_place_tools.py` from the drafts (red on base: 47 of 61, each for
  the missing argument, field, function or refusal; PLAN § 6).
- [x] Docs, same commit: `docs/mcp.md`'s `update_task(task_id, title?, notes?, section_id?,
  project_id?, after_id?, before_id?, …)` and a paragraph on a place; `docs/api.md`'s `PATCH`
  paragraph on `after_id` / `before_id`.
- [x] Show the drop gate's teeth once: plant a change in the web's drop (pass `below` as
  `None`), see `verify/web_drops.sh` go red, restore, confirm with `cmp`.
- **Verify:** the frontmatter's `verify:` (ruff, the suite, the place tests by name, the
  drop differential, two doc greps, the Chromium smoke under the lock). `tests/test_upload_tools.py`
  stays out of P1.
- **Touches:** `src/cairn/db/tasks.py`, `src/cairn/web/api/{schemas,write}.py`,
  `src/cairn/web/routes/tasks.py`, `src/cairn/web/mcp.py`, `docs/{api,mcp}.md`,
  `tests/test_task_place_tools.py`.

## Phase P2 — Uploads through the MCP, one function with multipart; the whole gate
**Satisfies:** R1, R2, R3, R6 (uploads), R7 (uploads) · **Depends on:** P1
**Goal:** `upload_file` attaches a file from base64 or text, through the same function as the
multipart upload once the bytes are in hand; § 6 amended; then the profile's whole `verify`.

- [x] `routes/attachments.py`: `attach_file` lifted from `upload`'s `keep` and `finally`;
  `upload` calls it in a worker thread.
- [x] `api/attachments.py`: `file_on` as PLAN § 2 says (target and rule before the content;
  strict base64 with whitespace removed; the cap before `incoming`).
- [x] `mcp.py`: `Caller.config`; `tool()` catches `Refused`; `upload_file` (not destructive),
  its description (who, what it answers, about 3 MB, the multipart routes); `INSTRUCTIONS`.
- [x] Tests: `tests/test_upload_tools.py` from the drafts (red on base: 19 of 20; the
  transport's 413 is green on base and pins R3); `tests/test_mcp.py::TOOLS` gains
  `upload_file`; `tests/browser/smoke.py` step 13 counts 22.
- [x] Docs, same commit: `docs/mcp.md` row `upload_file(name, task_id or project_id,
  content_base64 or text)` and its size paragraph; `docs/api.md`'s Uploads line naming
  `upload_file`; AGENTS.md § 6's bullet gains "An upload through the MCP …" (PLAN § 2's words).
- [x] Deferral ledger: walk P1 and P2 for "not fixed here", "later", "follow-up", "deferred"
  and confirm each names a seed with a ROADMAP entry (the rest of the parity work is
  `issues/mcp-parity.md`).
- [x] For a person, once: read `upload_file`'s and `update_task`'s descriptions in the tool list
  as a model would see them (no gate reads them as a whole).
- **Verify:** the frontmatter's `verify:`: ruff, the whole suite, both new files by name, the
  drop differential, the doc and AGENTS greps, then both smokes, each alone under the lock.
- **Touches:** `src/cairn/web/routes/attachments.py`, `src/cairn/web/api/attachments.py`,
  `src/cairn/web/mcp.py`, `docs/{api,mcp}.md`, `AGENTS.md`, `tests/test_upload_tools.py`,
  `tests/test_mcp.py`, `tests/browser/smoke.py`.
- **Amendment (2026-12-04, remediation R1 of review 1):** P1 and P2 reopened and bundled into
  one commit, since the findings land in files both phases touch. F1 (P1): a place a task
  already has changes nothing with a trashed task between it and its neighbour, or its
  parent's subtasks after it, on both surfaces. F2 (P1): a subtask given its own `section_id`
  is refused with the subtask's sentence, for an editor and for a viewer, as base answers.
  F3 (P2): an `upload_file` name with stray spaces, a newline, empty, or past the length limit
  is stored as a multipart upload stores the same file name. O1 (P2): the name is cut to its
  last part through the multipart route's own `basename`. Each finding's surviving mutant is
  killed by the new tests. P2's gate covers P1's; one run of it on the final tree stands in
  for both. The tool list is unchanged (22).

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
