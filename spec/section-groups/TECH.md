---
slug: section-groups
title: Groups inside sections, as collapsible swim lanes
kind: feature
appetite: big
status: blocked
branch: feature/section-groups
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: The grouping model and the API pair
  status: done
  satisfies:
  - R1
  - R2
  - R4
  - R9
  - R10
  - R11
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  verify: grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_groups.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P2
  name: The grouped list, its control and the lane add rows
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R6
  - R8
  - R9
  - R12
  - R14
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: downhill
  attempts: 1
  verify: grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_group_view.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P3
  name: Folds on the server, and drag within lanes
  status: done
  satisfies:
  - R5
  - R7
  - R12
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: downhill
  verify: grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_group_folds.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P4
  name: The browser smoke at desktop and phone widths
  status: done
  satisfies:
  - R3
  - R5
  - R6
  - R7
  - R12
  - R13
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: downhill
  verify: grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 3bc982c
  verdict: changes-requested
  blocked_reason: cycle 4 quick check F1 (LOW) pinned by the foreman in e9accae; the ship call is the maintainer's
  cycle: 4
---

# TECH.md — Groups inside sections, as collapsible swim lanes

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/section-groups/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work (docs, tests, isolated leaf
  modules). Any phase touching the profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the
  calling shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (1, 2, 3, 7,
  8, 9 and § Conventions; PLAN § 3); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
  The previous cycle on `main` carried no other project-level last-phase item.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- **Before P1:** the branch is rebased onto the cycles that landed on `main` before it
  (`field-library-activity`, `mcp-field-tools`, `rights-before-render`, `team-field`,
  `list-sort`). Read what landed where PLAN § 2 "What this cycle needs from the earlier ones" and
  § 5 name queue drift. If one of them landed without what that list needs, stop and ask.
- **No migration.** Every `verify:` checks that nothing under `src/cairn/db/migrations/` differs
  from the branch this one stacks on, `feature/list-sort` (amendment 1 below). If the build finds
  it needs one, it stops and asks; it would be `008`. The check reads tracked and staged files
  only (an untracked new file passes it, probed), so stage per code-build's staging rule (Step 6)
  before running `verify:`.
- Each new test says in its docstring what it pins, and fails on the base (the rebased tree before
  P1) by its assertion, or by importing a module the base lacks, unless PLAN § 6 marks it a pin.

## Amendments

1. **(2026-12-01, P1) The migrations gate's reference.** The branch is stacked on
   `feature/list-sort` (built, in review), not rebased onto a `main` that holds it, so `main`
   lacks list-sort's `007_view_settings.sql` and `git diff --quiet origin/main --
   src/cairn/db/migrations/` was red on the base (exit 1) before any of this cycle's work. Every
   phase's gate now diffs against `feature/list-sort`, which asks exactly what the gate meant:
   this branch adds no migration. When this branch is rebased onto a `main` that holds list-sort,
   the reference goes back to `origin/main` in the same step. list-sort's migration is `007`, not
   PLAN's `008`, so a migration this cycle needed would be `008`.
2. **(2026-12-01, P1) No team field type on this tree.** `team-field` has not landed, and the
   stacked tree has no `team` type. The groupable field types are one table,
   `grouping.FIELD_LANES` (type → how a value names its lane and where the lane sorts), in the
   shape of `ordering.FIELD_KEYS`, instead of `fields.GROUPABLE`: its keys are the groupable
   types (`single_select`, `person`), and `fields.py` is not changed. `tests/test_list_groups.py`
   fails when a field type is neither in that table nor named not groupable, as list-sort's R1
   fixture does for `VALUES_BY_TYPE`, so the `team` type cannot land unclassified. Grouping by a
   team field (its table entry, its lane look, its tests) moves to whichever of this cycle and
   `team-field` lands second; no team type is faked here. Seed:
   `issues/group-by-team-field.md` (filed at P4's ledger walk).
3. **(2026-12-01, P2) Files P2 touched beyond its list.** `cairn.db.users.disabled_ids` (one
   read per page, only for a person grouping) tells a disabled person's lane from a settable
   one, beside the archived options the single-select split already reads, so a lane's
   `settable` costs no read per lane. The refusal words `VALUES` ("this task's fields") moved
   from `routes/fields.py` to `routes/tasks.py`, which the lane add row now asks with, and
   `routes/fields.py` imports them back (it already imports from `routes/tasks.py`; the other
   way round would be a cycle). `tests/test_list_view.py`'s `buttons` helper reads the sort
   from a `hx-vals` that may also carry `group`, and skips the Group by items, which post no
   sort: the control's menu gained them, which is this phase's change. § Invariants 2's
   own-view bullet and `docs/architecture.md`'s matching line name the grouping now; P3 adds
   the folds.
4. **(2026-12-01, P3) The fold route's edges, and one more pin.** A `section` that isn't ASCII
   digits naming a section of this project is a 404, like an unknown id; a bad `folded` or a
   lane whose grouping isn't the list's (or is `none`), or whose value isn't `none` or ASCII
   digits, is a 400. `tests/test_group_folds.py` also pins the live-section prune on every fold
   write (a planted "prune nothing" survived the planned tests, so the test was added), and
   checks `cairn.js`'s drag groups, `put` function, `ROW_ITEMS` and add-row selector by text;
   their behaviour in a browser is P4's smoke. `README.md`'s list paragraph names folding
   here, where folds are drawn.
5. **(2026-12-01, P4) Spec ids out of the tests.** The new test modules named R-IDs in their
   section headings and two docstrings; § Conventions keeps spec ids out of source, and a
   sibling cycle's gate now greps `tests` too, so P4 rewrites them as plain words. The smoke
   step's refused drops each drag a lane's last row along a path that crosses only lanes of
   other values, since Sortable takes a row into any lane of its own value it passes over.
6. **(2026-12-01, P2) The lane's inset, by the maintainer's ruling of 2026-12-01.** Having seen
   P4's screenshots, the maintainer ruled that a lane header sits one visible step inside its
   section, its chevron one step in from the section header's chevron as in the approved
   mockup, an editor's list included. The fixed 20 px inset put an editor's lane chevron 1 px
   from the section's, because the editor's section header sets a grip (10 px) and a gap
   (`--s1`) before its chevron. The inset is now `--lane-inset` on `.lane` (20 px, and 12 px at
   phone width or under a coarse pointer, as before), and on a list whose section headers carry
   a grip (`.list:has(.section__grip)`) the lane toggle adds the grip and the gap to it. Every
   viewer's lane chevron now sits 15 px inside its section's on the desktop and 7 px on the
   phone; a reader's list draws exactly as before. Step 15 gains `lane-inset`, which measures
   that step for an editor (Ada) and a reader (Bo) at both widths and asserts they are equal and
   positive; it was red (1 px against 15 px) with the editor rule taken out. Everything else in
   the approved design is unchanged.
7. **(2026-12-01, review cycle 1) Remediation: P3 and P2 reopened, tests only.** The review's
   F1 (R5): `views.forget_section` is right, but the one delete test removed section 9 with 19
   kept, ids that share no leading digits, so a lane prefix without its `/` (the review's mutant
   v05) passed it. `tests/test_group_folds.py` now also folds section 1 and sections 10 to 19,
   with a lane in each, deletes 1, and checks that every fold of 10 to 19 is still stored and
   drawn, sections and lanes alike; v05 turns it red. The review's two coverage notes, both P2's
   tests: a field lane's add with the task rule refused (adding to the project still allowed) is
   a 403 naming the task's fields that leaves no task, value or history row, red under the
   review's t03 (the check taken out, the add goes through); and the grouped-asks test's extra
   teams and options take ids past every task's, so a template answer asked by a lane's value id
   can't pass for one settled by a task's, red under the review's s09. No production code
   changed. Each reopened phase's gate is its own plus what P4's adds (the smoke script's grep
   and the smoke). One combined run stood in for the steps they share: P2's and P3's named test
   files, then P4's gate as written, whose full suite and smoke serve all three phases. The two
   phases commit together: they share this amendment and that one run.
8. **(2026-12-02, integration after review cycle 2) R2's team columns are now built; P1 and P2
   reopened.** The branch was restacked onto `feature/list-sort`, which now holds `main` and
   with it `team-field`'s `team` type (migration `007`; list-sort's view settings moved to
   `008`, so a migration this cycle needed would now be `009`, and the gate still diffs against
   `feature/list-sort`). `test_every_field_type_is_groupable_or_named_not` went red on `team`,
   as amendment 2 meant it to: this cycle lands second, so it adds the entry. A `team` entry in
   `grouping.FIELD_LANES` runs a team column's lanes by the team's name ignoring case, then id,
   each drawn as the team's colour pill (the owning-team lane's tag, now one helper both use),
   "No value" last; every team can be given, since teams are never archived. The lane add row,
   `/api/v1` and `list_tasks` needed no change beyond the entry: they already set and parse any
   `FIELD_LANES` column. Both test fixtures gain a team column whose values differ from each
   task's owning team, so the choices, lanes and order, page, control, add-in-lane, API and MCP
   tests cover it beside the person column; each new assertion was red on `eb9f27c` (a 400 for
   the column, or a missing choice) and is green now. `docs/api.md`, the `group` description of
   `list_tasks` in `src/cairn/web/mcp.py` and `README.md` name team columns. Seed
   `issues/group-by-team-field.md` is `adopted:section-groups`. P1's gate is its own plus P4's
   grep and smoke (P2's already was, amendment 7); one run of P1's and P2's named test files and
   then P4's gate as written stood in for both. The two phases commit together: they share this
   amendment and that run.
9. **(2026-12-02, review cycle 3) Remediation: P1 and P2 reopened, tests only.** The review's
   F1 (R4): `_team_lane` orders a team's lane by name, but both fixtures made their teams in
   name order, so id order was name order and the review's mutant tl2 (team lanes by id)
   passed all 806 tests. `tests/test_list_groups.py` now makes its teams Beta, Ops, alpha, Ops,
   and `tests/test_group_view.py` makes Desk before Crew. The existing named-lanes test turns red
   under tl2, and under a by-id mutant of each team kind alone (the owning team, a team column):
   the review's ot5 was killed by a crash on a task with no team, not by the order, so a
   well-formed one was added. The class: person lanes (the assignee and a person column) were
   already pinned, since `abby` is made after Ada and Bo, and their by-id mutants were red before
   this change and still are. The grouped page's test also checks that every lane but an
   option's runs by name ignoring case, "No value" last, in the Program section, so the page pins
   the order directly as well as through the page-equals-API test. No production code changed.
   Each reopened phase's gate is its own plus P4's grep and smoke; one run of P1's and P2's
   named test files and then P4's gate as written stood in for both. The two phases commit
   together: they share this amendment and that run.
10. **(2026-12-02, review cycle 4, a scoped check) Foreman: one test, tests only.** The check's F1
   (R4, LOW): the page's board makes Bo, Cy and Eve in name order, so a page-only re-sort of person
   lanes by id (its mutant pgPI) passed all 806 tests; the API test already pinned it. A new test
   in `tests/test_group_view.py` makes Abe last and names him first, gives him a Program task's
   assignee and Lead, and checks that both person groupings draw his lane first on the page, by
   name, "No value" last, in the API's order. It is the check's own probe, kept as a test.

---

## Phase P1 — The grouping model and the API pair
**Satisfies:** R1, R2, R4, R9, R10, R11 · **Depends on:** —
**Goal:** one module turns a stored or requested grouping into lanes in the right order, and
`/api/v1` and `list_tasks` take `group` and return each task's group. Observable through the API
and the MCP before any page changes.

- [x] The groupable field types, in one place: `grouping.FIELD_LANES` (`single_select`,
      `person`; the `team` type moves to whichever of this cycle and `team-field` lands second,
      amendment 2; this cycle landed second and added it, amendment 8), not `fields.GROUPABLE`.
- [x] `src/cairn/db/grouping.py` (new): `Group`, `choices`, `parse` (the regex for `field:<id>`;
      `tasks.Invalid('group: "<as sent>" isn\'t one of this list\'s groupings.')`), `resolve`,
      `current` (the own grouping if it resolves, else the default if it resolves, else none;
      `own` true while an own row exists, stale or not; PLAN § 2), `Lane`, `split` (place: option index with archived options; casefold
      name, then id; "No value" last; only lanes with rows), per PLAN § 2 → The model. Module
      docstring: what a grouping is, and that the page and the API share it.
- [x] `src/cairn/db/views.py`: `VIEW_KEYS = ("sort", "group")`; the module docstring's key list
      names `group`.
- [x] `src/cairn/web/api/read.py`: `project_tasks` takes `group: FromQuery[str | None] = None`;
      `tasks_of_project(…, group=None)` parses a given group after `project_or_404` and the
      sort, else `grouping.current`; orders by section rank, lane, sort; never stores it.
      `ROUTES` untouched.
- [x] `src/cairn/web/api/schemas.py`: `Group(key, id, name)`; `Task.group: Group | None |
      UnsetType = UNSET`. `src/cairn/web/api/shape.py`: `task_list` fills it only when grouped.
- [x] `src/cairn/web/mcp.py`: `list_tasks` gains `group` (inline `Annotated` with a description
      of the forms, the default and `none`), one docstring sentence, the pass-through. Nothing
      else in the file; still `read_only=True`.
- [x] Docs, same commit: `docs/api.md` (the `GET /projects/{id}/tasks` row; a paragraph after the
      sort's: forms, default, order, the `group` member, the 400); `docs/mcp.md` (the `list_tasks`
      row); `docs/architecture.md`'s map gains `grouping.py`.
- [x] `tests/test_list_groups.py`: PLAN § 6 P1 (R1, R2, R4, R9 with a stale own grouping
      falling back to a usable default and a stale default falling to none, R10, R11).
- [x] *Integration (amendment 8):* `team` in `grouping.FIELD_LANES`, lanes by team name
      ignoring case, each the team's pill; the fixture's team column in the choices, lanes and
      API/MCP tests; `docs/api.md` and the `list_tasks` text name team columns; the seed adopted.
- [x] *Review cycle 3 (amendment 9):* the fixture's teams are made out of name order, so the
      named-lanes test tells lanes by name from lanes by id for both team kinds.
- **Verify:** `grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_groups.py && uv run pytest && uv run python -m tests.browser.smoke`
  (retuned at the integration after review cycle 2 to add P4's steps, amendment 8).
- **Touches:** `src/cairn/db/fields.py`, `src/cairn/db/grouping.py`, `src/cairn/db/views.py`,
  `src/cairn/web/api/{read,schemas,shape}.py`, `src/cairn/web/mcp.py`, `docs/api.md`,
  `docs/mcp.md`, `docs/architecture.md`, `tests/test_list_groups.py`.

## Phase P2 — The grouped list, its control and the lane add rows
**Satisfies:** R1, R2, R3, R6, R8, R9, R12, R14 · **Depends on:** P1
**Goal:** the list draws lanes for the view's grouping, the control sets it and the project's
default, a lane's add row pre-fills its value, view-only people see the same lanes with nothing
to edit, and rendering asks the rule no more than ungrouped.

- [x] `routes/projects.py`: `list_context` reads `grouping.current` and builds each section's
      and the loose block's `lanes` (`None` ungrouped), each lane's settable flag (PLAN § 2 →
      Who sees it), the control's label and Group by entries; renames the context's `groups`
      (sections) to `sections` everywhere it is read, the `settle` line included.
- [x] `routes/views.py`: `/view` takes `group`; `/view/reset` drops both view keys;
      `/view/default` takes `group`, parses both before the write, writes `set_default(…,
      "group", …, unset="none")`, one `activity.project(…, "group", before, after)` row when it
      changed, and drops the editor's own `group` with their `sort`.
- [x] `routes/tasks.py`: `add_task` takes `group` and `value` (PLAN § 2 → `add_task`): parse
      before the write; inside it, after `create` and `created`, `require_changes` or
      `editing.require(…, TASK, …)` on the writer, then the value and its activity row.
- [x] Templates: `components/section.html` (today's body verbatim when ungrouped; lanes
      otherwise, with `data-lane`, the lane's `.rows` id `rows-<sid|loose>-<value id|none>`, its
      add row; one rows loop with a one-include body shared by both paths, the place
      `subtask-rows` changes, PLAN § 2 → Amendment); `components/lane_value.html` (new); `components/view_control.html` (label, Group
      by, "Reset" while `sort` or `group` is own); `projects/list.html` (the renamed `sections`).
- [x] `static/css/cairn.css`: the lane rules exactly as PLAN § 2 → CSS lists them (the approved
      subheads design: 20 px inset, hairline under the header, no hover fill, 12 px chevron,
      13 px pill at `2px 10px`, 12 px tabular count, 34 px tall, `var(--s2)` above each lane,
      rows not indented, the outlined "No value" pill, the −90° folded chevron; at phone width
      44 px tall, 12 px inset, pills at most 240 px). Tokens only, so dark needs no rule.
      *Amended 2026-12-01 (ruling):* the inset is one step inside the section's chevron on
      every list, an editor's included (amendment 6).
- [x] `tests/test_editing.py`: the walk's form gains `"group": "assignee"`; `/view/default` still
      walked; the B19 pin (PLAN deviation row 1): for every person in the rights matrix,
      `can_edit(P, PROJECT)` equals `can_edit(t, ASSIGN)` and `can_edit(t, TASK)` for a task just
      made in P.
- [x] `tests/test_group_view.py`: PLAN § 6 P2 (R1 and R3 with the page-equals-API order check,
      R2's rendered menu, R6 posting each lane's rendered form and the split test, R8, R9 (a
      stale own grouping draws the default's lanes; a stale default draws none), R12
      with the view-only marks, R14 as grouped ≤ ungrouped and flat in N, importing
      `rights-before-render`'s `statements` spy). Lane headers carry no `hx-*`.
- [x] `rights-before-render`'s HTML pins: rewrite with the pin's own switch, read the diff, and
      say in the commit body that it is confined to the view control's menu. A change in a
      section or a row is a finding: stop and fix it, never rewrite past it.
- [x] `README.md`'s list paragraph names grouping by a field, same commit.
- [x] *Review cycle 1 (amendment 7):* a field lane's add refused by the task rule leaves
      nothing; the grouped-asks test's extra teams and options take ids past every task's.
- [x] *Integration (amendment 8):* the board's team column in the lanes, header, page-order,
      control, add-in-lane and view-only tests; `README.md` names team fields.
- [x] *Review cycle 3 (amendment 9):* the board's teams are made out of name order, and the
      grouped page checks that every lane but an option's runs by name ignoring case.
- **Verify:** `grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_group_view.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke`
  (retuned at review cycle 1 to add P4's steps, amendment 7).
- **Touches:** `src/cairn/web/routes/{projects,views,tasks}.py`,
  `src/cairn/web/templates/components/{section,lane_value,view_control}.html`,
  `src/cairn/web/templates/projects/list.html`, `src/cairn/web/static/css/cairn.css`,
  `tests/test_editing.py`, `tests/test_group_view.py`, the HTML pins, `README.md`.

## Phase P3 — Folds on the server, and drag within lanes
**Satisfies:** R5, R7, R12 · **Depends on:** P2
**Goal:** each person's section and lane folds are kept on the server and drawn on every load,
for view-only people too; drag stays within lanes of one value.

- [x] `src/cairn/db/views.py`: `views.mark(conn, project_id, user_id, key, entry, on, *, prune,
      cap=None)` (read on the write connection, set or unset one entry, run the key's `prune` on
      the writer, keep at most `cap` entries when given, delete the row when empty), with
      `views.live_sections(project_id)` as the fold keys' prune and `views.FOLD_CAP = 500` as
      their cap; `subtask-rows`' `expanded` passes its own prune and no cap (PLAN § 2 →
      Amendment); section ids as integers. Also `views.forget_section(conn, project_id,
      section_id)` (exact integer, whole prefix up to `/`). The docstring names `section_folds` and `group_folds` as
      list state.
- [x] `routes/views.py`: `POST /p/{id}/view/fold` per PLAN § 2 → Routes (404 for a section not
      in the project, 400 for the loose block with no lane, the lane key parsed and its value
      `none` or ASCII digits, 204).
      `routes/projects.py`: `delete_section` calls `views.forget_section` in its write;
      `list_context` reads both fold keys and marks sections and lanes folded.
- [x] `components/section.html`: `is-folded` and `aria-expanded` from the store for sections and
      lanes.
- [x] `static/js/cairn.js` per PLAN § 2 → `cairn.js`: the fold handler (`.lane, .section`,
      optimistic, chained `htmx.ajax` posts from `document.body`, never the toggle; no
      `hx-post`); an `htmx:confirm` hold so a `#view` redraw waits for pending fold posts;
      `cairn:folded` removed once and the `onLoad` re-apply gone; quick-add and `n` open and
      post every folded ancestor; `sortables()` (only on `[data-sortable-tasks]`) groups by
      `tasks:<data-lane>`, and only `data-lane-any` lists get a `put` function; a drop into a
      lane-less section redraws the list; `recount` on every `htmx:afterSwap` in `#view` and
      after a drop, hiding a lane at 0, counting `ROW_ITEMS = ":scope > .task-row, :scope >
      .task-branch"` (named once; PLAN § 2 → Amendment); `n` and quick-add take
      `.add-task:not([data-add-subtask])`.
- [x] `tests/test_editing.py`: the fold route joins `ALLOWED` as "your own view of a project".
- [x] `tests/test_group_folds.py`: PLAN § 6 P3 (R5 posting the rendered tokens, with the
      ungrouped fold, the 9-and-19 delete, the cap and the value check; R7 with
      `data-sortable-tasks` absent for viewers and while sorted; R12's folding for a view-only
      person).
- [x] `AGENTS.md` § Invariants 2: `list-sort`'s bullet on a person's own view names folds too;
      `docs/architecture.md`'s matching line, same commit.
- [x] *Review cycle 1 (amendment 7):* deleting section 1 keeps every fold of sections 10 to
      19, section and lane alike.
- **Verify:** `grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_group_folds.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke`
  (retuned at review cycle 1 to add P4's steps, amendment 7).
- **Touches:** `src/cairn/db/views.py`, `src/cairn/web/routes/{views,projects}.py`,
  `src/cairn/web/templates/components/section.html`, `src/cairn/web/static/js/cairn.js`,
  `tests/test_editing.py`, `tests/test_group_folds.py`, `AGENTS.md`, `docs/architecture.md`.

## Phase P4 — The browser smoke at desktop and phone widths
**Satisfies:** R3, R5, R6, R7, R12, R13 · **Depends on:** P3
**Goal:** grouping, folding, the lane add row and drag work in a real browser at both widths, and
the PR's screenshots exist.

- [x] `tests/browser/grouping.py` (new), smoke step 15 on 127.0.0.1:8795 with its own data
      directory, on `tests/browser/step10.py`'s pattern. Named checks, per PLAN § 6 P4:
      desktop 1440 × 960 `group-by-select`, `lanes-and-counts`, `fold-lane-section` (the count
      shows while folded), `reload-keeps-folds`, `fold-then-regroup` (fold, change the grouping
      at once, reload: kept), `same-person-elsewhere`, `others-unchanged`, `stale-local-folds`,
      `add-in-lane`, `quick-add-opens-lane`, `drag-in-lane`, `drag-across-sections`,
      `refused-drops` (onto another value's lane in the same and another section, and onto a
      non-empty section without the value's lane: no `/t/*/move` request, the row back in
      place), `group-names` (each lane's `Sortable.get(el).option('group').name` shared only by
      its value; a `put` function only on `data-lane-any`), `view-only`; phone 375 × 812, touch,
      `phone-lanes` (for an option, a team and a person lane with long names: toggle height at
      least 44 px, value, name and count rectangles overlapping vertically, the name truncated,
      `no_sideways`).
- [x] `tests/browser/smoke.py` runs it as step 15 (its docstring's step count and ports);
      `AGENTS.md` § Commands says steps 1–15 and ports 8791–8795, same commit.
- [x] `--shots`: `group-desk-light`, `group-desk-dark`, `group-phone-light`, `group-phone-dark`:
      a scene shaped like the approved mockup (two sections; a single select with three coloured
      options and a "No value" lane; one lane folded; sorted by due date), for the PR's question
      and the comparison below.
- [x] Human checklist, design match (no gate sees it): the four screenshots, set beside the
      approved subheads mockup (PLAN § 2 → Visual design; the foreman supplies the mockup, which
      is kept outside the repo), match it at desktop and phone widths, light and dark: the
      header's inset, hairline and no hover fill; the 12 px chevron; the 13 px pill; the count;
      the outlined "No value" pill; the folded chevron; rows not indented; the add row under the
      rows. A mismatch is fixed in the CSS before the phase is done.
      *Amended 2026-12-01 (P4 build):* compared by the builder, not judged: hairline, no hover
      fill, 12 px chevron, 13 px pill, count, outlined "No value", the −90° folded chevron, rows
      not indented and the add row under them match, in both themes. One difference is left to
      the maintainer: an editor's section header and rows carry a grip column the mockup lacks,
      so the lane's 20 px inset puts its chevron in line with the section's chevron and the rows'
      ticks, where the mockup has it one step in from both; a `padding-left` of about 40 px would
      restore the step. At phone width a grouped view control's label now takes its own line
      (`.view-sort:has(.view-sort__group)`), so it reads whole, as the mockup's does.
      - 2026-12-01: the maintainer ruled on that difference: the step is restored on every
        list (amendment 6), and the four screenshots are retaken.
- [x] Human checklist (no gate sees these): the screenshots read well (pills and avatars,
      counts, the control's label); folding and dragging work with a thumb; § Invariants 2's
      amended bullet reads plainly.
      *Amended 2026-12-01 (P4 build):* prepared, not judged: the four screenshots are made for
      the PR's question, and the reading is the maintainer's there.
- [x] Deferral ledger: walk P1–P4's bodies and commit bodies (after the plan's last commit) for
      "do not fix here", "known limitation", "left as a follow-up" and the like; each has an
      `issues/{slug}.md` from the `ISSUE.md` template and a `ROADMAP.md` entry. None is planned.
      *Amended 2026-12-01 (P4 build):* one found: grouping by a team field (amendment 2), filed
      as `issues/group-by-team-field.md` with its `ROADMAP.md` entry.
- **Verify:** `grep -q 'grouping' tests/browser/smoke.py && git diff --quiet feature/list-sort -- src/cairn/db/migrations/ && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke`
  (the profile's full verify).
- **Touches:** `tests/browser/grouping.py`, `tests/browser/smoke.py`, `AGENTS.md`.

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
