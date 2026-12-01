---
slug: rights-before-render
title: Settle editing rights before rendering
kind: refactor
appetite: small
status: in_review
branch: refactor/rights-before-render
base: main
current_phase: done
last_updated: '2026-12-01'
phases:
- id: P1
  name: Pin the base's HTML and answers
  status: done
  satisfies:
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && git diff --quiet HEAD -- src && test -f tests/golden/rows/rights.json && env -u CAIRN_GOLDEN uv run pytest && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_row_html.py && sh spec/rights-before-render/remediation/C1-F2-fixtures-named.sh && git diff --quiet HEAD -- tests/golden tests/test_row_html.py && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_row_rights.py tests/test_row_html.py tests/test_editing.py && ! grep -q 'issues/rights-before-render.md' AGENTS.md && grep -q 'settle(' AGENTS.md && test -f issues/pane-rights-before-render.md && grep -q 'issues/pane-rights-before-render.md' AGENTS.md && grep -q 'issues/pane-rights-before-render.md' ROADMAP.md && uv run python -m tests.browser.smoke
- id: P2
  name: Settle row answers in the handler
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R5
  - R6
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && git diff --quiet HEAD -- tests/golden tests/test_row_html.py && env -u CAIRN_GOLDEN uv run pytest && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_row_rights.py tests/test_row_html.py tests/test_editing.py && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_editing.py::test_editing_queries_use_indexes && ! grep -q 'issues/rights-before-render.md' AGENTS.md && grep -q 'settle(' AGENTS.md && test -f issues/pane-rights-before-render.md && grep -q 'issues/pane-rights-before-render.md' AGENTS.md && grep -q 'issues/pane-rights-before-render.md' ROADMAP.md && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: e401c3a
  verdict: changes-requested
  blocked_reason: 'F2: golden regeneration rule not in AGENTS.md; F1: index gate blind to an aliased scan'
  cycle: 1
---

# TECH.md — Settle editing rights before rendering

The **context engine and finite-state machine** for building this refactor. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/rights-before-render/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; read
  Clarifications Q1 (ruled A: the three list pages and every row fragment; the other templates
  keep asking, with a seed).
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01-03.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
  **Artifact-deliverable R-IDs.** Some requirements are met by a *committed document* — a research
  audit, a protocol doc, an assessment — not by CLI-observable behaviour. Attach such an R-ID to the
  phase that produces and commits the artifact, and give that phase a content `verify:`
  (`test -f …`, a `grep -q` for the sections that must exist) rather than forcing a CLI drive.
  **Say so in the phase body**, because it changes who can grade it: `code-review` blinds its reviewer
  to all of `spec/`, so an R-ID whose evidence lives there is graded by the *orchestrator*, not the
  blind reviewer. Naming it in `TECH.md` is what lets the review skill route it correctly instead of
  reporting an unverifiable requirement.
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work (docs, tests, isolated leaf
  modules). Any phase touching the profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3 — the circuit breaker
  runs on this file, not on session memory.
- `verify`: the exact command that proves the phase (prefer driving the real CLI, not just tests —
  wrap CLI drives in the profile's `throwaway environment` helper, `<helper> sh -c "…"`, so they hit
  a disposable instance, never the developer's real data). A gate carrying `$( )` or quoting the
  calling shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`;
  REVIEW.md's "Cycle {n}" mirrors it and the ≤3-cycle bound is graded against it. `--verdict approved`
  also clears `review.blocked_reason` unless one is passed explicitly.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
  The previous cycle's last phase carried no other project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.

---

## Phase P1 — Pin the base's HTML and answers
**Satisfies:** R4 · **Depends on:** —
**Goal:** the HTML of every page and row fragment the cycle covers, the rule's answers over a
person × target matrix, and a check that every answer a page uses is the rule's, captured from the
untouched tree and committed with **no source change**, so P2 is graded against the base and not
against itself (PLAN § 6, P1).

- [x] `tests/test_row_html.py`: a module docstring that says what it pins and that a cycle which
  changes this HTML on purpose rewrites the goldens with `CAIRN_GOLDEN=write` in a commit of its
  own. Fixed `today` (monkeypatch `cairn.web.filters.today` and `cairn.web.routes.mine.today`);
  every date in the data absolute, never derived from the real date; made-up people at
  `example.org`.
- [x] The matrix world, a builder in that module that P2's tests import (PLAN § 6 names every
  cell; each one kills a plausible wrong query): an admin who owns nothing; an assignee who edits
  nothing; an owning-team member; a project editor by user and one by team, each also listed on a
  private project they don't own; the owner of a public and a private project; an involved person
  who edits one home only; an outsider. A project with sections and a text and a select column.
  Tasks: top-level owned by a team and by no one; a subtask with its own assignee, unlike its
  parent's; a sub-subtask held only through its grandparent, once by assignee and once by team; a
  task homed in a public project and in a private one its editors can't see; a task whose only
  home is someone else's private project, with an assignee and an owning team; a trashed task a
  non-admin may edit.
- [x] Golden HTML, one file per (view, viewer) under `tests/golden/rows/`: the project list, team
  page and My Tasks as htmx blocks for the admin, a team member and a view-only person, one full
  page for each; a full `/t/<id>` (list with pane); and each row fragment: add task, complete from
  a row (with the pane open, by `hx-current-url`, and without), complete from a subtask, update
  from the pane, add subtask, homes add and remove with `mine=1`, history restore, a link from the
  pane, a field value from a row; with `p` and with `mine=1` where both apply. Include the remove
  that takes the viewer's rights away: the involved person removes the one home they edit, in My
  Tasks, and the out-of-band row comes back view-only. The test lists the goldens it expects and
  fails on a missing file and on a file in `tests/golden/rows/` that no case reads.
- [x] Normalisation, the only one, in this order: the CSRF token (the `hx-headers` JSON and the
  `_csrf_token` inputs) to a constant, `?v=` followed by `[^"&\s]*` to `?v=`, relative times
  (`just now`, `\d+ min ago`, `\d+ h ago`) to a constant, each by a character-class regex on the
  raw HTML; then whitespace runs to one space and `>\s+<` to `><`. A self-check: every
  `id="task-N"` and the count of each view-only mark (the dotted checkbox, the plain-text title and
  values, the "View only" pill) are the same before and after normalising. On a mismatch write the
  normalised actual to `.local/` and fail with the path.
- [x] `tests/golden/rows/rights.json`: for every person × every target × every `Action` that
  applies (task actions on tasks, the missing id, `"5"` and `None`; `project`, `visibility` on
  projects; `field` on fields), the base's `editing.can_edit` answer, keyed by names, not ids. A
  test asserts the live `can_edit` matches it.
- [x] The page-level oracle: wrap the template global (the `can_edit` entry in the app's Jinja
  globals) to record every `(action, target) → answer` it returns in a request; after the request,
  compare each with `editing.can_edit` on a fresh read. Run it for every person on the three list
  pages, and on every request the goldens make. Green on the base.
- [x] Capture: run `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py` once on the
  untouched tree; run it again without the variable and confirm green; run it twice more to show
  determinism (no golden changes, `git status` clean after the second).
- [x] Stage by path, never `-A` (code-build Step 6). `src/` is untouched: the gate checks
  `git diff --quiet HEAD -- src` on the staged tree.
- **Amendment (build, P1):** the normalisation gains one step after the relative times: the
  history's instants (`YYYY-MM-DDTHH:MM:SSZ` in `<time datetime>`, and its `… UTC` title)
  become a constant, each by a character-class regex. They are stamped by SQLite's clock (the
  `activity.at` column's default), so a fixture can't fix them, and every fragment that logs a
  change (homes, restore, links) drew a different instant on each run. Seen red on the second
  run, then deterministic over three runs. The goldens are stored one tag per line for reading;
  the comparison removes those line breaks, so what is compared is the normalised string. My
  Tasks is pinned for two more viewers (an assignee, and a subtask's assignee) than the minimum.
- **Amendment (remediation, review cycle 1, F2):** reopened, since the goldens are this phase's
  and their regeneration rule lived only in the module's docstring.
  - [x] `AGENTS.md` names them: the regeneration command in § Commands, and in § Invariants 9
    what `tests/golden/rows/` holds, the command, and that a rewrite is a commit of its own.
    `git ls-files tests` and `git grep` for a fixture written on an environment variable find
    no other fixture a command writes, so § 9 says these are the only ones.
  - [x] Class checker `remediation/C1-F2-fixtures-named.sh`: every directory under `tests/`
    holding a non-Python file is named in § 9, and every test that writes on `<VAR> == "write"`
    has its `<VAR>=write uv run pytest <file>` in § Commands and § 9, with the commit rule.
    Red on HEAD's `AGENTS.md`, green after (`.local/remediation1/`, not committed).
  - [x] Gate retuned by adding: P1's own steps, then the checker, then P2's added steps
    (the goldens unchanged, the three modules, the text checks, the browser smoke). The gate
    ran once on the combined tree with P2's remediation, and the commits are apart (disjoint
    files): P2's gate run stood in for every step the two share; P1's own extras (`src`
    unchanged, `rights.json`, the pin module alone, the checker) ran once beside it.
- **Verify:** ruff over the tree; `src` unchanged; `rights.json` exists; the full suite and the
  pin module by path, with `CAIRN_GOLDEN` unset so a leaked variable can't rewrite and pass.
- **Touches:** `tests/test_row_html.py`, `tests/golden/rows/`.

## Phase P2 — Settle row answers in the handler
**Satisfies:** R1, R2, R3, R5, R6, R7 (R4 kept from P1) · **Depends on:** P1
**Goal:** the three list pages and every row fragment settle their editing answers in the handler,
in a number of statements that doesn't grow with rows, from `cairn.db.editing`, and render the
P1 goldens unchanged (PLAN § 2).

Tests first, red on the base where PLAN § 6 says:
- [x] `tests/test_row_rights.py`, importing P1's builder, with one spy: a trace callback on
  `db._writer` and every `db._readers` entry, attached after `connect` returns, and on readers
  opened later through a patched `cairn.db.connect`; a statement is rights when a
  `cairn/db/editing.py` frame is on its stack, render-time when a `.html` frame is.
  - Counts: each list page rendered once unmeasured, then at N = 2 and N = 40; rights and total
    statement counts equal, rights at least 1 (PLAN § 6 for the mix and viewers).
  - Settled keys: wrap the global; at its first call in a request, snapshot the keys the handler
    settled. A call is the pane's only when a pane template is on the stack and `task_row.html`
    is not (PLAN § 6 lists the pane's templates); every other call must ask a settled key. Also no
    rights statement during render outside the pane's templates. Over the list pages and every
    row fragment P1 pins.
  - The set form: `editing.can_edit_many` equals `rights.json` for each action over mixed ids,
    with duplicates, an empty set, `"5"` and `None` (imported inside the test).
  - The guard: templates (no viewer-flag test inside `{% %}` tags, allowlisting the sidebar's
    `/admin` link); `src/` outside `cairn/db/editing.py` (no `editing._…`, no `project_editor(`,
    the literal `"cairn.can_edit"` only in `http.py`); by AST, `settle` and `can_edit_many` never
    name `can_edit`, and `settle` writes only membership in `can_edit_many`'s result.
  - Each test's docstring says what it guards, without R-ids.
- [x] Run the module on the tree before the source change and record which tests are red and why
  (the counts, the settled keys and the set form red; the guard green) in the commit body.

The change:
- [x] `src/cairn/db/editing.py`: `can_edit_many(conn, user, targets, action) -> frozenset[int]`;
  the private one-statement `TASK` query (`json_each(:ids)`, `TASK_VISIBLE`, `_EDITS` per home,
  a `root`-carrying recursive walk with `UNION ALL`); other actions loop a private single-target
  function, never the module attribute `can_edit`; `can_edit`'s `TASK` branch uses the same query
  with one id; a target `int()` accepts answers as that number, one it refuses is `False`; an
  empty set returns with no statement. `require` unchanged. Docstring's last paragraph:
  templates read answers their handler settled through `cairn.web.http`, for the list pages and
  row fragments, and ask the global elsewhere.
- [x] `src/cairn/web/http.py`: `settle(request, *, tasks=(), project=None, fields=())` beside the
  global, writing, for every target asked, whether it is in `editing.can_edit_many`'s result,
  under `(action value, id)`; `None` ids skipped. The global is unchanged.
- [x] Settle after the write, on a read after it commits, before returning, in
  `routes/projects.py::project_page`, `routes/mine.py::mine_page`, `routes/teams.py::team_page`,
  `routes/tasks.py` (`add_task`, `_changed`, `add_subtask`, `add_home`, `remove_home`,
  `restore_value`), `routes/attachments.py::_answer`, `routes/fields.py::_value_changed` (PLAN § 2
  table).
- [x] `tests/test_editing.py`: `test_editing_queries_use_indexes` checks the set query in place of
  `_HOLDS`; the `watching` docstring no longer says templates ask for rows. The route walk, its
  `ALLOWED` and `ANYONE_WHO_SEES` sets and its assertions are unchanged.
- [x] `AGENTS.md` § Invariants 2 (R7; graded by the orchestrator's read of the text as well as the
  gate): rewrite "Templates ask the same function" to say the list pages and row fragments read
  answers their handler settled with `http.settle(…)` from `editing.can_edit_many`, and the other
  templates ask through the global. Replace the known-limitation line so it no longer cites
  `issues/rights-before-render.md` and instead says the pane, comments, attachments, the project
  form and the field picker still read rights during rendering →
  `issues/pane-rights-before-render.md`. The gate requires `settle(` and
  `issues/pane-rights-before-render.md` in `AGENTS.md` and bans `issues/rights-before-render.md`
  there.
- [x] `docs/architecture.md`'s Editing paragraph: the same change, pointing to the rule, not
  restating it.
- [x] The seed: `issues/pane-rights-before-render.md` from the `ISSUE.md` template
  (`status: unshaped`, `kind: refactor`, `appetite: small`, `lane: public`): the pane's four
  actions, each comment's control, attachments, the project form and the field picker still ask
  during render (GOAL Q1, ruled A); and its `ROADMAP.md` entry with `**Seed:**` pointing at it.
- [x] Human checklist (no gate sees it): § Invariants 2's new wording, `docs/architecture.md` and
  the `editing.py` docstring read plainly and agree with each other and the code.
- [x] Deferral ledger: walk P1's and this phase's bodies and the build's notes for "do not fix
  here", "known limitation" or "left as a follow-up"; each needs an `issues/` file and a
  `ROADMAP.md` entry. The plan filed none; this phase files `pane-rights-before-render`.
- [x] Stage by path, never `-A` (code-build Step 6).
- **Amendment (build, P2):** the pane's allow-list in `tests/test_row_rights.py` names the
  pane's own templates (`task_detail.html` and the parts it alone includes, the comments, the
  attachments, the picker, `subtask.html`, and `attachments/changed.html` for its history's
  restore ask) and leaves out the layout and the sidebar. Both ask nothing, and every block of a
  full page renders with the layout on the stack, so listing them would have let a full page's
  header and rows ask unsettled: a strictly tighter check than PLAN § 6 wrote. The row
  fragments in `routes/tasks.py` and `routes/attachments.py` settle through one helper beside
  `row_context`, `settle_rows`, which passes the row ids and the project `row_context` kept to
  `http.settle`; it decides nothing. Red on base (`.local/`, not committed): the counts
  (project 9 → 85 rights statements at N = 2 → 40, team 6 → 120, My Tasks 6 → 120), the
  settled keys (30 of 32 cases; the two empty My Tasks ask nothing) and the set form (8, no
  `can_edit_many`) red; the guard green. After: 6, 1 and 1 rights statements at both sizes.
- **Amendment (remediation, review cycle 1, F1):** reopened, since this phase moved the index
  gate onto the aliased set query, whose plan names `task` as `t`.
  - [x] `test_editing_queries_use_indexes`: a plan may scan only what its query builds (its
    `WITH` tables, read from the query text, and `json_each`); any other name after `SCAN`,
    whatever the alias, fails, and the message names it. Fails closed on an alias it doesn't
    know. No production change.
  - [x] Red against E3 (the walk started from every task: `scans ['t']`), green on HEAD's
    source; HEAD's regex passed E3.
  - [x] Sweep (`.local/remediation1/mutants.py`, not committed; verdicts from pytest's exit
    code and JUnit collected count): 14 mutants that scan, over the walk's start (E3, `+t.id`,
    widened by an unindexed column), its join (`+t.id`, `CROSS JOIN`) and the filters (the
    outer ids, dropped or `+t.id`; the home, home-to-project, team and visibility filters of
    the set query; the editor-team filter of all three queries; both single-home queries),
    all killed by the pin; HEAD's regex passed every one. Four pass the pin and all three
    rights modules, recorded as equivalent: the start as a join from `ids` and the step's
    join written the other way round (the same plan); `+pe.project_id` (SQLite turns to the
    editor table's user and team indexes, a search by the viewer's grants); and the start
    widened by `OR t.parent_id IS NULL`, which reads every top-level task through
    `task_parent`: an index search, not a scan, so outside what a plan gate can see, and
    the extra roots change no answer.
  - [x] Gate retuned by adding the pin by its node id.
- **Verify:** ruff over the tree; `tests/test_row_html.py` and `tests/golden/` unchanged since P1
  (`git diff --quiet HEAD -- …` on the staged tree, HEAD being P1's commit); the full suite and the
  three modules by path with `CAIRN_GOLDEN` unset; the `AGENTS.md`, seed and ROADMAP text checks;
  the browser smoke (the profile's full verify, at the cycle's end).
- **Touches:** `src/cairn/db/editing.py`, `src/cairn/web/http.py`, `src/cairn/web/routes/projects.py`,
  `mine.py`, `teams.py`, `tasks.py`, `attachments.py`, `fields.py`, `tests/test_row_rights.py`,
  `tests/test_editing.py`, `AGENTS.md`, `docs/architecture.md`, `issues/pane-rights-before-render.md`,
  `ROADMAP.md`.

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
