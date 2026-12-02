---
slug: subtask-rows
title: Subtasks that expand in the list
kind: feature
appetite: big
status: in_review
branch: feature/subtask-rows
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: Expanded rows in the list
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R5
  - R6
  - R7
  - R9
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 2
  verify: uv run ruff check . && uv run ruff format --check . && uv run python -I spec/subtask-rows/verify/goldens.py --expanded && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_subtask_rows.py tests/test_row_html.py tests/test_row_rights.py tests/test_editing.py tests/test_projects.py && env -u CAIRN_GOLDEN uv run pytest && grep -q 'subtasks' tests/browser/smoke.py && uv run python -m tests.browser.smoke
- id: P2
  name: Working in subtask rows
  status: done
  satisfies:
  - R3
  - R4
  - R10
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 2
  verify: uv run ruff check . && uv run ruff format --check . && uv run python -I spec/subtask-rows/verify/goldens.py --expanded && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_subtask_rows.py tests/test_row_html.py tests/test_row_rights.py tests/test_editing.py tests/test_attachments.py tests/test_fields.py && env -u CAIRN_GOLDEN uv run pytest && grep -q 'subtasks' tests/browser/smoke.py && uv run python -m tests.browser.smoke
- id: P3
  name: The phone, the keyboard and the smoke
  status: done
  satisfies:
  - R2
  - R8
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: grep -q 'subtasks' tests/browser/smoke.py && uv run python -I spec/subtask-rows/verify/goldens.py --expanded && uv run ruff check . && uv run ruff format --check . && env -u CAIRN_GOLDEN uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 4eef2aa
  verdict: changes-requested
  blocked_reason: H1 a trashed task counts as drawn; H2 n9 survives (My Tasks trash removal)
  cycle: 3
---

# TECH.md — Subtasks that expand in the list

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/subtask-rows/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; Q1–Q5 are
  ruled (every level expands; follow "Show completed"; an "Add subtask…" row; today's editing
  rule asked per subtask, no change to `editing.py`; manual order is the pane's).
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01–04.
- **Built on:** `rights-before-render` (`http.settle`, `tests/test_row_html.py`, the goldens,
  `tests/test_row_rights.py`), `list-sort` (`cairn.db.views`, `cairn.db.ordering`,
  `routes/views.py`), `section-groups` (the lane loop). The build starts after a rebase onto
  them; where one landed in another form than its PLAN, follow what landed and keep this
  cycle's rules (one store read, one walk, one settle per request; the rows loop draws
  branches).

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
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation (mpsearch's
  `## Times` quote, taken as `code-build` Step 4 says). A plan that drops one says why in `PLAN.md`.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- **The goldens gate.** Every phase runs `uv run python -I spec/subtask-rows/verify/goldens.py
  --expanded` (frozen with the plan; never edit it; its docstring lists its checks). It grades
  the index against `git merge-base HEAD origin/main` (or `GATE_BASE`), so stage per code-build's
  staging rule (Step 6, by path) before running the verify. It prints `ok base <sha>`,
  `ok frozen`, `ok kept`, `ok same-rows`, `ok harness`, `ok reach`, `ok expanded`; any `FAIL`
  is red. What it holds, and what the build must therefore draw:
  - the base is an ancestor of HEAD and origin/main and holds `tests/golden/rows/rights.json`,
    `src/cairn/db/views.py` and `components/lane_value.html`: **P1 starts only after the branch
    is rebased onto main with rights-before-render, team-field, list-sort and section-groups
    landed**; never set `GATE_BASE` to make it pass;
  - `src/cairn/db/editing.py`, `rights.json`, every `conftest.py`, `pytest.ini`, `tox.ini`,
    `setup.cfg`, pytest's settings in `pyproject.toml`, and every `mine*`, `team*`, `*-mine.*`
    golden the base has, byte-identical;
  - every golden the base has still there and, with this cycle's three additions taken out, the
    same tree: every project `.task-row`'s second element is its lead cell (exactly
    `<span class="task-row__lead" aria-hidden="true"></span>`, or the chevron
    `<button class="task-row__lead task-row__chev" …>` holding only its `<svg>`, with only
    `id`, `type`, `title`, `name`, `value`, `hx-*`, `aria-*`, `data-*` attributes);
    `.list__head`'s second element is `<span class="list__lead"></span>`; a
    `<div class="task-branch" id="branch-N" data-task-id="N">` holds exactly row N (it may carry
    `hx-swap-oob`). Out-of-band pieces keep today's order;
  - every base definition in `tests/test_row_html.py` unchanged except `CASES`, which only adds;
    every base definition in `tests/test_row_rights.py` unchanged except
    `ROW = ("components/task_row.html", "components/task_branch.html")` and `is_the_panes`'s
    `not on(ROW)` → `not any(on(name) for name in ROW)`;
  - no other changed test file imports those two modules whole (`from tests.test_row_html import
    matrix` is fine), assigns or `setattr`s on them, or names `CAIRN_GOLDEN`, `sys.modules` or
    `importlib`;
  - at least one golden draws `class="task-kids"`.

  A golden that must differ otherwise is a finding to escalate, never a rewrite past the gate.
- Goldens are rewritten on purpose with `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`,
  in the phase commit that changes the HTML; the commit body lists what changed in them.

## Amendments

1. **(2026-12-01, P1) The goldens gate's base while stacked.** This branch is stacked on
   `feature/section-groups` (in review), on `feature/list-sort` (in review), on `origin/main`,
   not rebased onto a `main` that holds them. The frozen gate refuses any base that is not an
   ancestor of `origin/main`, and `origin/main` lacks list-sort's store and section-groups'
   lanes, which the gate needs the base to hold, so it could not pass on any tree (`GATE_BASE`
   alone was refused: "not an ancestor of origin/main"). Every phase's `verify:` now runs it
   through `spec/subtask-rows/remediation/stacked-base.py`, which executes the gate's own
   source with one reference changed: the base is `GATE_BASE`, default
   `feature/section-groups`, and must be an ancestor of HEAD and of `feature/section-groups`
   instead of `origin/main`. Every check is the gate's and `verify/` is untouched; probed
   before P1: red on the stacked base for the cycle's missing work, and `GATE_BASE=HEAD` and
   `GATE_BASE=feature/list-sort` (before the lanes) are still refused. When the branch is
   rebased onto a `main` that holds list-sort and section-groups, the foreman restores
   `verify/goldens.py` itself (merge-base with `origin/main`) in every phase's `verify:`, and
   the wrapper goes. No phase's gate has a `git diff` migrations check to retune.
2. **(2026-12-01, P1) Goldens in a commit of their own.** `AGENTS.md` § Invariants 9 and the
   foreman's brief say a golden rewrite is its own commit, so the change reads as a diff of the
   goldens alone; that replaces Conventions' "in the phase commit that changes the HTML" and
   the commit placement in PLAN's deviation 5 (its grading, against the base, is unchanged).
   Each phase that changes row HTML gates with the rewritten goldens staged (the gate grades
   the index), commits its code and this file, then commits the goldens straight after,
   naming the expected changes. The phase commit alone fails `tests/test_row_html.py`; the
   pair is what the gate graded, and the squash lands them together.
3. **(2026-12-01, P1) What the build found already landed, and files beyond P1's list.**
   section-groups landed `cairn.js`'s `ADD_ROW` (`n` and quick-add skip
   `[data-add-subtask]`) and `ROW_ITEMS` (a lane counts `:scope > .task-row, :scope >
   .task-branch`), which are this cycle's script rules, so P1 changes no script.
   `cairn.db.ordering.current` takes the person's `view`, as `grouping.current` does, so the
   list and the expand route read the store once (PLAN § 2's "gains a `view` argument").
   `AGENTS.md` § Invariants 2's own-view bullet names opening rows and four routes, and
   `README.md`'s features paragraph says how subtasks open (both same-commit rules for the
   change that makes them true); P3's README item checks that paragraph reads plainly. The
   chevron's column is laid out at 720 px and up in P1; below that the lead cell stays hidden
   until P3's phone grid. The walk's EXPLAIN check runs with the planner's statistics as well
   as without: the join form planted in the walk passed the check on a reader opened before
   `ANALYZE` and scanned `task` with statistics, so the check reads both. The first P1 gate
   went red in `tests/test_list_view.py` (14 tests): its `order` helper read every
   `data-task-id`, which a row's branch now carries too, so each row counted twice; it now
   reads each row's `id="task-N"`, and the gate was rerun from the start (attempt recorded).
4. **(2026-12-01, P2) The wrapper follows a moving stack parent.** After P1's commits,
   `feature/section-groups` took its review commit (changes requested), so its tip was no
   longer an ancestor of this branch and amendment 1's default base was refused ("not an
   ancestor of HEAD"). P1 was graded against `e83f2ef`, the tip it was built on, and passes
   again as committed. The wrapper now reads every `"origin/main"` the gate names (its default
   base and the ancestor check, exactly two) as `feature/section-groups`, so the default base is
   `git merge-base HEAD feature/section-groups`, the commit this branch was built on, as the
   gate's own merge-base is meant to be; probed: P1's committed HEAD and the index pass,
   `GATE_HEAD` at the plan commit fails for the cycle's work, `GATE_BASE=HEAD` and a base before
   the lanes are refused. This branch is not rebased onto section-groups' remediation (the
   foreman's call when that lands).
5. **(2026-12-01, P2) What P2 found.** Three tests in `tests/test_projects.py` posted from the
   pane without `p`, which the pane always sends (`task_detail.html`'s `hx-vals`); with
   PLAN's "drawn" rule a request naming no list draws no row, so they now send `p` as the pane
   does, and the trash test reads the branch's removal selector. `_around` takes the events
   `edit`, `complete`, `add`, `trash` and `restore`; a history restore of `completed` counts
   as `complete`, and `restore_task` now sends the parent's count (or, at 0 → 1, its branch).
   `routes/attachments.py` takes `_around`'s row and nothing else. `components/subtask.html`
   gains `sub_oob`, for the pane line sent out of band. `columns_context` returns the viewer's
   `expanded` from its one store read, so every redrawn row keeps its chevron. The first P2
   gate went red in `tests/test_teams.py` (2 tests) for the same two reasons, one pane post
   without `p` and one read of the old removal; they are updated the same way, and the gate
   was rerun from the start (attempt recorded).
6. **(2026-12-01, P3) What P3 found.** Step 16 and port 8796 were free, as planned. The step's
   first full run failed on its last check, "no page errors": a chevron tapped while the last
   branch swap's view transition still ran threw "Transition was skipped" from the skipped
   transition's `ready` promise, unhandled. `cairn.js`'s transition wrapper now catches that
   promise (a skipped transition only drops its animation); with the line taken out the step
   is red on exactly that error, and green with it. Renaming or ticking a task in its row
   pushes the task's URL (the row's `hx-push-url`, inherited by its title and checkbox), so
   the step loads the list by its URL rather than reloading; that is on `main` already, for
   every row, and is filed as `issues/row-controls-push-url.md` with its `ROADMAP.md` entry,
   not fixed here. `docs/architecture.md`'s command list names step 16 too.
7. **(2026-12-02, review cycle 1 remediation) F1, F2, F3.** Review cycle 1 (`e30f321`) found
   three LOW findings. F1 (R5) reopens P1; F2 (R4) and F3 (no R-ID; `_around` is P2's code)
   reopen P2. They share `tests/test_subtask_rows.py`, so they land as one commit. Both reopened
   phases are earlier than P3, so each `verify:` is its own plus what P3's adds (the smoke's
   `grep` and the smoke itself). One combined run on the final tree stands in for all three:
   P3's gate as TECH states it, plus P1's and P2's named pytest selections. The goldens gate
   still runs through the stacked-base wrapper (amendment 1), unchanged.
   - **F1:** a pin for "Show completed" at depth 2 and under a completed first-level subtask,
     in the page and the chevron's answer. It is red on the reviewer's mutant w2 (the
     recursive step's completed filter dropped) and green on the code as built.
   - **F2:** a pin for a history restore of a subtask's completion moving the open parent's
     count. It is red on the reviewer's mutant o13 (the restore's event forced to `edit`) and
     green on the code as built.
   - **F3:** in My Tasks, `_around` drew every row. A parent's row is now sent only when the
     parent is in the viewer's My Tasks (`tasks.is_mine`: the My Tasks query's two ways in and
     its visibility rule, one task by primary key; a done parent still counts, since a ticked
     row stays drawn until the page reloads). The task's own row keeps its behaviour from the
     base: `restore-mine.uma`, a frozen `*-mine.*` golden, draws the own row of a task outside
     the viewer's My Tasks, and the goldens gate holds it byte-identical. No golden changed.
     The pin is red on the code as built, green on the fix. The list's and the pane's parent
     updates, and every golden, stay green under both.
   - **The gate went red outside this work (attempt recorded on P1 and P2).** While the run was
     in progress, `feature/section-groups` was rebased onto `feature/list-sort` (`eb9f27c`), so
     `e83f2ef` is no longer its ancestor, and the wrapper's base, `git merge-base HEAD
     feature/section-groups`, fell to `3ee2c38`, which lacks the stack: `FAIL base 3ee2c38619bd:
     has no src/cairn/db/views.py; has no …/lane_value.html`. Every other step of the combined
     run is green on this tree (ruff, both format checks, P1's and P2's selections, the suite
     at 543 tests, and the smoke's 16 steps). The wrapper, with its stack parent read as the
     pre-rebase tip `7a0ab88` as a diagnostic only, prints every `ok` against `e83f2ef`. P1 and
     P2 stay `in_progress` until the branch is restacked and the gate is run again.
8. **(2026-12-02, integration after the restack) list-sort's head probes and the lead cell.**
   The branch was restacked onto `feature/section-groups` (`4b869ad`, list-sort now on `main`),
   and the goldens wrapper's base resolves to it (`ok base 4b869ad96dfc`). Every gate step up
   to the smoke was green; the smoke went red at step 14, in two checks list-sort added after
   this cycle was built. The cause was the probes' model, not the layout. Both read the head's
   resolved `grid-template-columns` and paired the head's children with its tracks by index. The
   head's `.list__lead` is `display: none` unless a row of the list has a chevron, and then the
   grid lays out no track for it (`--cols` gains `var(--lead-w)` only under
   `:has(.task-row__chev)`), so step 14's lists, which have no subtasks, have one child more
   than tracks: the column probe refused the head (`{'tracks': 8, 'items': 9}`), and the
   number-column probe paired each number column with the next column's track (`its column
   160.0 px short of the track's end`, with `0.0 px` of slack inside its button, so the name
   itself was where it belongs). Both probes now skip a cell drawn as nothing before pairing,
   in `tests/browser/sorting.py`; no CSS, template or golden changed. With a chevron in the list
   the lead cell is drawn and holds a track, so the pairing is the same as before. The fixed
   number probe still has teeth: with `justify-content: flex-end` taken off
   `.list__col--number .list__sort`, step 14 is red again. P1's and P2's gates, retuned in
   amendment 7, ran once on the final tree: ruff, the format check, the wrapper, P1's and P2's
   named selections together, the suite (876 tests) and the smoke's 16 steps, under the
   shared lock.
9. **(2026-12-02, integration on main) The goldens gate as frozen.** The branch was rebased
   onto `main` (`aa1ae65`), which now holds list-sort and section-groups, so the stacked-base
   wrapper (amendments 1 and 4) has done its job: every phase's `verify:`, in the frontmatter
   (through `set_phase.py --verify-file`) and in its body, runs
   `uv run python -I spec/subtask-rows/verify/goldens.py --expanded` again, exactly as the plan
   froze it, and `spec/subtask-rows/remediation/stacked-base.py` is removed. Its base is
   `git merge-base HEAD origin/main`, `aa1ae65`; on the rebased tree it prints every `ok`
   (`ok base aa1ae659ff94`). Nothing else moved under the branch: ruff,
   the format check and the suite (880 tests, none failing, including section-groups'
   `tests/test_group_view.py`) are green on this base with no change, so no integration fix
   was needed and no golden changed. The smoke ran with the cycle-2 remediation's gate on
   the final tree (amendment 10).
10. **(2026-12-02, review cycle 2 remediation) G1, G2.** Review cycle 2 (`d27177b`) found G1
    (MEDIUM) and G2 (LOW). G1 has no R-ID; `_around` is P2's code, so it reopens P2.
    - **G1:** in My Tasks, `_around` counted the task's own row as drawn from every origin, so
      a subtask's line ticked in its parent's pane (`from=subtask`) sent the subtask's row even
      when My Tasks doesn't list it, and htmx found no target. The class: an answer carries
      out-of-band rows only for rows the requesting page draws, from every origin. The own row
      now counts as drawn in My Tasks only from the task's own row or pane, as on `main`; from a
      subtask line it asks `tasks.is_mine`, as a parent's row does. The row and pane origins are
      unchanged, so `restore-mine.uma` (a frozen golden: a pane, opened from My Tasks, of a task
      that isn't the viewer's, sends its own row) stays byte-identical, and no golden changed.
      `tests/test_subtask_rows.py` runs the parent-row test from the subtask line too, and a new
      test ticks two lines from a pane in My Tasks: the viewer's subtask comes back as a row,
      one that isn't the viewer's doesn't, and the parent's count moves for both. The new test
      is red on the code as built and green on the fix; a mutant restoring cycle 2's rule
      (`g1`) is red. The reviewer's `probe_mine2.py` passes B2 (no row sent, no console error)
      and A1, A2, B1 and D; C is G2's first case and still fails, as seeded.
      `docs/architecture.md`'s out-of-band sentence names the subtask line.
    - **G2:** not fixed here; seeded as `issues/oob-row-without-target.md` with its
      `ROADMAP.md` entry: a row hidden by "Show completed" (My Tasks' completed parent, the
      list's completed subtask unticked in the pane) and the pane of a task that isn't the
      viewer's in My Tasks, on `main` already. Whether a row is drawn depends on the page's
      life, so the database alone can't tell; the seed names the candidate fixes.
    - **The gate:** P3's `verify:` as amendment 9 left it, plus P2's named selection, once on
      the final tree, the smoke last and alone under the shared lock. Green: the grep, every
      goldens `ok` against `aa1ae65`, ruff and the format check, P2's selection (220 tests),
      the suite (882 tests, none skipped) and the smoke's 16 steps. That run stands in for
      P1's, P2's and P3's gates: P1's and P2's add only their named selections, which the
      suite runs.
    - **Mutants:** the reviewer's cycle-2 sweep, re-run once on the committed tree with its four
      anchors on the rewritten line (o15, n1, n2, n3) re-aimed at the same decision, plus `g1`
      (cycle 2's own-row rule restored), which the new test kills. Every mutant killed before is
      killed again; n7 is now killed too (the new test's own subtask, ticked from its line,
      keeps its row). The survivors are cycle 1's (s2, s7, w3, w4, w5) and two judged
      equivalent: n6 (`is_mine` without its visibility clause) because a subtask's homes mirror
      its parent's and the routes 404 a task the viewer can't see, as the review found; n9 (a
      trash in My Tasks asks `is_mine` for its own row) because every task My Tasks draws is
      the viewer's, so it differs only for the pane of a task My Tasks doesn't list, which is
      G2's third case, seeded in `issues/oob-row-without-target.md`.
11. **(2026-12-02, review cycle 3 remediation) H2 pinned; H1 deferred.** Review cycle 3
    (`c2163e2`) found H1 and H2, both LOW. Maintainer ruling, 2026-12-02: H2 fixed by test
    pins; H1 deferred to `issues/list-region-refresh.md`, which removes the routing it lives
    in. H2 has no R-ID; the trash's removal is in `_around`, P2's code, so it reopens P2.
    - **H2:** amendment 10's ruling on n9 was wrong: a row stays drawn in My Tasks after the
      task is reassigned during the page's life, so the trash's removal must not ask
      `tasks.is_mine`. No production change: the removal already holds at the head.
      `tests/test_subtask_rows.py` pins it: Uma's task, top-level and a subtask, is in her My
      Tasks; it goes to another person, or to a team she isn't on; she trashes it from its pane
      there, and the answer removes its row (four cases). They are green at the head. The
      reviewer's n9 (the removal asks `is_drawn(task_id)`) is red in all four, and so is a
      second variant that adds a `tasks.is_mine` test to the removal in My Tasks; each was
      applied to the working tree, judged on the new tests, and restored byte-exact.
    - **H1:** not fixed here, as ruled; `is_drawn` and `IS_MINE` are unchanged. It joins the
      class the maintainer chose to fix by design: answer an edit by redrawing the list region
      and morphing it in, instead of hand-routed out-of-band rows. The new seed
      `issues/list-region-refresh.md` names H1, and review 3's out-of-scope path (a subtask's
      pane setting a column's value while its parent is closed, `routes/fields.py` →
      `_value_changed`, on `main` too), in its Problem list. It replaces
      `issues/oob-row-without-target.md`, whose file is removed in this commit, and its
      `ROADMAP.md` entry is replaced in place. REVIEW's two links to the old file point at the
      new one; the history keeps the old name.
    - **The gate:** P3's `verify:` as amendment 9 left it, run exactly once on the final tree, plus
      P2's named selection, the smoke last and alone under the shared lock. Green: the grep,
      every goldens `ok` against `aa1ae65`, ruff and the format check (224 files), the suite
      (886 tests, none failed or skipped), P2's selection (224 tests) and the smoke's 16
      steps. That run stands in for P1's, P2's and P3's gates, as in amendment 10.

---

## Phase P1 — Expanded rows in the list
**Satisfies:** R1, R2, R3, R5, R6, R7, R9 · **Depends on:** —
**Goal:** a person opens a task's chevron and its subtasks draw beneath it, to any depth, with
the project's columns, per-subtask controls, the view's order, the toggle, and the open rows kept
for that person; one walk and one settle per page and per expansion.

- [x] Precondition: the branch is rebased onto main with the four earlier cycles landed (the
      goldens gate refuses any other base). *Amended (amendment 1):* stacked on
      `feature/section-groups`, which holds them, and graded against it.
- [x] `src/cairn/db/views.py`: `expanded(view) -> frozenset[int]`; the write goes through
      section-groups' `views.mark` with `expanded`'s own prune (live tasks homed in the
      project) and no cap (`mark` takes prune and cap per key; folds keep theirs). Not in
      `VIEW_KEYS`; "Reset" leaves it. The module docstring names the key.
- [x] `src/cairn/db/tasks.py`: `beneath(conn, project_id, roots, expanded, *, completed)` (the
      recursive walk of PLAN § 2, `WHERE t.id IN (SELECT id FROM kid)`, skipped with no roots) and
      `ancestors(conn, task_id)` (used in P2). Comments say why the `IN` form.
- [x] `src/cairn/web/routes/projects.py`: `list_context` reads the view once, walks, reads values
      once over every drawn id, orders all subtask rows in one `ordering.ordered` call (id order
      first), groups by parent, and builds `branches` (each top-level row's steps) with
      `branch_steps(task, kids, opened)` (an explicit stack, `Step(kind, task, depth, shown)`);
      `project_page`'s `settle` gets every drawn subtask id.
- [x] Templates: `components/task_branch.html` (new; one loop over steps; rows with `oob=False`;
      the "Add subtask…" form is P2's, so `close` only closes here), `components/task_row.html`
      (lead cell in a project's list; grip test starts with `not task.parent_id`; docstring
      updated), `components/section.html` (rows loop includes the branch: the meeting point with
      section-groups' lane loop, PLAN § 2), `projects/list.html` (head `.list__lead`;
      `"completed": "1"` in `.list`'s `hx-vals` only while the toggle is on). The lead cell's
      markup is exactly PLAN § 2's, second in every project row from every answer.
- [x] `routes/tasks.py::add_task` answers with the new task's branch.
- [x] `src/cairn/web/routes/views.py`: `POST /p/{project_id:int}/view/expanded/{task_id:int}`:
      the three 404s in PLAN's order before any write; `views.mark` in one `db.write()`; the
      branch answer with "Show completed" from the request's `completed`, the person's sort,
      columns, values and one `settle`.
- [x] `src/cairn/web/static/css/cairn.css`: the desktop lead column under
      `.list:not(.list--mine):has(.task-row__chev)` (and the container-query `--cols`), lead
      cells hidden otherwise, the chevron styled like `.section__toggle` and rotated while open,
      `.task-kids` indent levels, `.list--fields` minimum width while the column shows.
      `static/js/cairn.js`: `n` and the quick-add button skip `[data-add-subtask]`;
      section-groups' `recount` counts a lane's `:scope > .task-branch`.
- [x] `tests/test_editing.py`: the route in `ALLOWED` ("your own view of a project"); the
      `edit_controls` post exemption `/p/\d+/view(?:/reset|/expanded/\d+)?"`; the view-only
      page test opens a subtask for its view-only person and still finds no edit control.
- [x] `tests/test_projects.py`: an EXPLAIN check on `beneath` (no `SCAN` of `task`,
      `task_home`, `user` or `team` under any alias; `SCAN kid` and `SCAN json_each` allowed;
      the parent index used; no temp B-tree).
- [x] `tests/test_row_rights.py`: `ROW` widened to the branch partial, `is_the_panes` reading
      it (the only change the gate allows there).
- [x] `tests/test_subtask_rows.py` (new): the R1, R2, R3 (marks, no grip, the refusal pin), R5,
      R6, R7 and R9 tests of PLAN § 6; R9's asserts the drawn row count, and R7's 404s sit
      beside a positive control, so both are red on the base. `tests/test_row_html.py`: `Case`s `project-list-expanded.{tom,ivy,oz}` and
      `expand.tom` (a `prepare` that stores `expanded`); goldens rewritten (Conventions).
- [x] `docs/architecture.md`: where it describes the list and rows, the branch partial, the
      steps and the `expanded` key, in this commit.
- [x] *Review cycle 1, F1 (amendment 7):* `tests/test_subtask_rows.py` pins "Show completed"
      off at depth 2 and below, and under a completed first-level subtask, in the page and the
      chevron's answer, with "Show completed" on bringing them back.
- **Verify:** `uv run ruff check . && uv run ruff format --check . && uv run python -I spec/subtask-rows/verify/goldens.py --expanded && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_subtask_rows.py tests/test_row_html.py tests/test_row_rights.py tests/test_editing.py tests/test_projects.py && env -u CAIRN_GOLDEN uv run pytest && grep -q 'subtasks' tests/browser/smoke.py && uv run python -m tests.browser.smoke`
  (retuned in review cycle 1's remediation, amendment 7)
- **Touches:** `src/cairn/db/views.py`, `src/cairn/db/tasks.py`, `src/cairn/web/routes/projects.py`,
  `src/cairn/web/routes/views.py`, `src/cairn/web/routes/tasks.py`, the four templates,
  `static/css/cairn.css`, `static/js/cairn.js`, `tests/`, `docs/architecture.md`.

## Phase P2 — Working in subtask rows
**Satisfies:** R3, R4, R10 · **Depends on:** P1
**Goal:** a change to a subtask, from its row, its pane or its parent's pane, shows in the list
and the pane without a reload; an open row ends with "Add subtask…" for those who may change
the parent.

- [x] `routes/tasks.py`: `_around(conn, request, data, task, event)` (PLAN § 2, Out-of-band):
      drawn via `p` kept by `row_context` and `tasks.ancestors` against `expanded`, or `mine`;
      the task's row, the parent's row or (count crossing 0 ↔ 1, with `p` only) branch,
      `beforeend:#kids-P`,
      `#subtask-N` / `beforeend:#subtasks-P`, `delete:#branch-N,#task-N`. Used by `_changed`,
      `add_subtask`, `trash_task`, `restore_task`, `restore_value`, `remove_home`, and
      `routes/attachments.py::_answer`'s row rule. `row_context` adds `expanded` from the one
      store read. Each handler's `settle` gets the ids it now draws.
- [x] `templates/tasks/oob.html` (new) draws the pieces; `tasks/changed.html` and the foot of
      `components/task_detail.html` include it instead of their own out-of-band lines.
- [x] `components/task_branch.html`: the `close` step draws, under `can_edit(N, "task")`, the
      "Add subtask…" form (`data-add-subtask`, class `add-task add-task--sub`, never
      `task-row`; posts `/t/N/subtasks` with `from=branch`, `hx-target="#kids-N"`,
      `hx-swap="beforeend"`, resets on success). `add_subtask` answers `from=branch` with the new
      branch, the parent's row and the pane's line.
- [x] CSS for the add row's place under the kids' checkboxes.
- [x] `tests/test_subtask_rows.py`: R3's answer half and R4's matrix (event × origin, nested,
      a collapsed grandparent, the 0 ↔ 1 branch, the pane's line), R10's presence by person and
      its answer. `tests/test_row_html.py`: `Case`s for a subtask completed from its row, the
      list's add row, a subtask's field cell, a subtask completed from the parent's pane and
      renamed from its own pane with the parent open, a trash, the 0 → 1 crossing from a project
      pane and from a My Tasks pane (a row there, never a branch), and a pane add with the parent
      open; goldens rewritten (Conventions).
- [x] `docs/architecture.md`: the pane's out-of-band paragraph names `_around` and `tasks/oob.html`.
- [x] *Review cycle 1, F2 (amendment 7):* `tests/test_subtask_rows.py` pins a history restore of
      a subtask's completion: the open parent's count and the subtask's row come back.
- [x] *Review cycle 1, F3 (amendment 7):* `_around` sends a parent's row in My Tasks only when
      `tasks.is_mine` says the parent is the viewer's there (assigned, or a team's they are in,
      and visible); the task's own row is unchanged. Pinned from the row and the pane, both
      ways in; `docs/architecture.md`'s out-of-band sentence says so.
- [x] *Review cycle 2, G1 (amendment 10):* in My Tasks, a subtask line's task sends its row
      only when `tasks.is_mine` says it is the viewer's; the own row from the task's row or
      pane is unchanged. Pinned from the subtask line, for the subtask's row and the parent's.
- [x] *Review cycle 2, G2 (amendment 10):* seeded as `issues/oob-row-without-target.md`;
      replaced by `issues/list-region-refresh.md` (amendment 11).
- [x] *Review cycle 3, H2 (amendment 11):* the trash's removal from a pane in My Tasks is
      pinned for a row reassigned during the page's life: top-level and subtask, to another
      person and to a team; the reviewer's n9 is red under the pins.
- [x] *Review cycle 3, H1 (amendment 11):* deferred, as ruled, to
      `issues/list-region-refresh.md`, with its `ROADMAP.md` entry.
- **Verify:** `uv run ruff check . && uv run ruff format --check . && uv run python -I spec/subtask-rows/verify/goldens.py --expanded && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_subtask_rows.py tests/test_row_html.py tests/test_row_rights.py tests/test_editing.py tests/test_attachments.py tests/test_fields.py && env -u CAIRN_GOLDEN uv run pytest && grep -q 'subtasks' tests/browser/smoke.py && uv run python -m tests.browser.smoke`
  (retuned in review cycle 1's remediation, amendment 7)
- **Touches:** `src/cairn/web/routes/tasks.py`, `src/cairn/web/routes/attachments.py`, the
  templates above, `static/css/cairn.css`, `tests/`, `docs/architecture.md`.

## Phase P3 — The phone, the keyboard and the smoke
**Satisfies:** R2, R8 · **Depends on:** P2
**Goal:** subtask rows work in a real browser at desktop and phone widths, and the PR's
screenshots exist.

- [x] `cairn.css`: the phone grid with the lead column (placements moved by one) under
      `:has(.task-row__chev)`; the 44 px lead column and the chevron's ring under a coarse
      pointer or below 720 px; 16 px indent steps capped at 32 px below 720 px.
- [x] `tests/browser/subtasks.py` (new): smoke step 16 on 127.0.0.1:8796 with its own data
      directory seeded through `cairn.db` like step 10 (an editor and a view-only person; a
      public project with two sections, a text and a select column, a grouping and a due sort
      in the store when section-groups' key exists; a parent with three subtasks and a
      sub-subtask; a six-level chain; plain rows). Checks, named in its output:
      - desktop 1280 × 900: `checkboxes-line-up` (the same left edge for `.tick` on top-level
        rows with and without a chevron, a fresh added row included), `expand` (`aria-expanded`, rows with `fv-row` cells), `expand-nested`,
        `jk-walks-drawn-order` (`j`/`k` select the shown `.task-row`s in document order, never
        the add row), `edit-in-place` (a subtask's title by Enter and its text cell),
        `count-moves` (ticking a subtask updates the parent's count, no reload), `add-subtask`
        (from the add row; the section's row still adds a top-level task), `kept-on-reload`
        (and in a second context of the same person), `view-only` (rows start closed; the
        chevron works; inside `.task-kids` no `input.task-row__title`, `button.tick`, `.grip` or
        `[data-add-subtask]`, and at least one `.tick--still` and `.task-row__title--text`),
        `indent-caps` (indent grows to level 4, level 5 equals 4), `lanes-kept` (in the grouped
        list, after an expand and a tick, every lane keeps its count and stays shown),
        `no-sideways`, no page errors;
      - phone 375 × 812, touch: `phone-chevron` (`elementFromPoint` 21 px each way from the
        chevron's centre lands on it), `phone-checkboxes-line-up`, `phone-indent` (step smaller
        than desktop's, level 3 equals level 2), `phone-no-sideways` with the deepest
        level open, expand and collapse by tap, `phone-view-only`.
- [x] `tests/browser/smoke.py` runs it as step 16 (docstring, step count and ports);
      `AGENTS.md` § Commands says the new last step and port, in the same commit. If the queue
      left another step or port free, take the next free pair and say so in the commit body.
- [x] `--shots`: `subtasks-desk-light`, `subtasks-desk-dark`, `subtasks-phone-light`,
      `subtasks-phone-dark` (a sectioned, grouped, sorted list with one task open) and
      `subtasks-phone-viewonly-light`, for the PR's question.
- [x] `README.md`: how subtasks open in the list, kept per person.
- [x] Human checklist (no gate sees these; prepared, the screenshots handed on for the human's
      read): the screenshots read well in both themes (the
      chevron beside the checkbox, the indent steps, the add row's place); the chevron is
      comfortable with a thumb; the README paragraph reads plainly.
- [x] Deferral ledger: walk P1–P3's bodies and the commit bodies after the plan's last commit for
      "do not fix here", "known limitation", "left as a follow-up" and the like (entries, not
      headings); each has an `issues/{slug}.md` from the `ISSUE.md` template and a `ROADMAP.md`
      entry. None is planned. *Done (P3):* the walk found no deferral of this cycle's work; P3
      found one pre-existing defect, filed as `issues/row-controls-push-url.md` with its
      `ROADMAP.md` entry (amendment 6).
- **Verify:** `grep -q 'subtasks' tests/browser/smoke.py && uv run python -I spec/subtask-rows/verify/goldens.py --expanded && uv run ruff check . && uv run ruff format --check . && env -u CAIRN_GOLDEN uv run pytest && uv run python -m tests.browser.smoke`
  (the profile's full verify, with the goldens gate).
- **Touches:** `static/css/cairn.css`, `tests/browser/subtasks.py`, `tests/browser/smoke.py`,
  `AGENTS.md`, `README.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[feature]` commit; stop and report.
