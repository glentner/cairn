---
slug: row-meta-order
title: Put the due date first in a task's fields, so it sits in the same place on every row
kind: fix
appetite: small
status: in_review
branch: fix/row-meta-order
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: One order, due date first, at every width
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  depends_on: []
  parallel: false
  hammerable: false
  hill: crest
  verify: sh spec/row-meta-order/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_row_order.py tests/test_teams.py tests/test_column_widths.py tests/test_list_view.py tests/test_row_html.py && uv run python -I spec/row-meta-order/verify/goldens_reorder.py && uv run python -I spec/row-meta-order/verify/row_meta.py && uv run python -m tests.browser.widths --port 9115 && uv run python -m tests.browser.step10 --port 9112 && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 566425f
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Put the due date first in a task's fields, so it sits in the same place on every row

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/row-meta-order/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Evidence:** [`research/red-tests.patch`](research/red-tests.patch), the tests, red on the
  base; [`research/prototype.patch`](research/prototype.patch), the prototype's production diff,
  on which every step of P1's gate was green. No research fan-out: lean path.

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
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3 — the circuit breaker
  runs on this file, not on session memory.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the calling
  shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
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

---

## Phase P1 — One order, due date first, at every width
**Satisfies:** R1, R2, R3, R4, R5 · **Depends on:** —
**Goal:** a row draws its due date first, then its assignee and team, then its fields, in a
project's list and in My Tasks; the heads and grid tracks follow; on a phone the date leads the
line under the title and an empty item takes no place.

- [x] Apply `research/red-tests.patch` and run its tests on the unchanged `src/`, keeping the logs
      under `.local/row-meta-order/logs/`: `tests/test_row_order.py` red 4 of 4 for PLAN § 6's
      reasons, the head-order pins in `tests/test_column_widths.py` and `tests/test_list_view.py`
      red at index 1, `tests.browser.step10` red on My Tasks (the date 28 px in), `verify/row_meta.py`
      red (My Tasks' row order `assignee, due`), `verify/goldens_reorder.py` red (the goldens
      aren't rewritten yet).
- [x] `src/cairn/web/templates/components/task_row.html`: the due cell first in
      `.task-row__meta`; its whitespace and the assignee cell's trimmed, so an empty one is
      `:empty`; the header comment's order sentences (PLAN § 2, change 1).
- [x] `src/cairn/web/templates/projects/list.html`, `src/cairn/web/templates/mine/list.html`:
      Due date's head cell before Assignee's; the comment's order sentences (change 2).
- [x] `src/cairn/web/static/css/cairn.css`: the three `--cols` with Due date's track before
      Assignee's, each keeping its own width; in the phone block,
      `.task-row__meta > :empty { display: none; }` in place of the assignee's own rule; the
      comments that list the order (change 3).
- [x] Goldens: `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, committed on their own
      after the phase's commit (§ Invariants 9), subject `[fix] Build row-meta-order P1:
      regenerate the row goldens`. The gate runs on the tree with both.
- [x] No spec ids in the lines added under `src/` or `tests/` (`verify/no-spec-ids.sh`).
- [x] Docs: none change (PLAN § 3).
- [x] Before and after screenshots under `.local/row-meta-order/`: the phone list, My Tasks on a
      phone and the desktop list (`.local/row-meta-order/probe.py` on the base and on the built
      tree).
- [x] Deferral ledger (last phase): walk this phase's body and the build commits' bodies for "do
      not fix here", "known limitation", "left as a follow-up" and like phrases, and confirm each
      has an `issues/{slug}.md` seed and a `ROADMAP.md` entry. The one this cycle files,
      `issues/team-pill-under-team-section.md`, has its entry.
- [ ] **Human check (no gate sees it), open for the maintainer:** look at the before and after
      pictures: the date leading the phone's line reads well, and the wide Due date column one
      place left looks right.
- **Verify:** the frontmatter's `verify:`. `verify/row_meta.py` serves on 127.0.0.1:9113,
      `tests.browser.widths` on 9115 and `tests.browser.step10` on 9112, this cycle's own ports;
      `verify/goldens_reorder.py` finds its base as `${GATE_BASE:-$(git merge-base HEAD
      origin/main)}` and reads the working tree's goldens. The smoke binds shared fixed ports:
      run it alone, under the foreman's shared lock where sibling cycles run.
- **Touches:** `src/cairn/web/templates/components/task_row.html`,
  `src/cairn/web/templates/projects/list.html`, `src/cairn/web/templates/mine/list.html`,
  `src/cairn/web/static/css/cairn.css`, `tests/test_row_order.py`, `tests/test_teams.py`,
  `tests/test_column_widths.py`, `tests/test_list_view.py`,
  `tests/browser/step10.py`, `tests/browser/widths.py`, `tests/golden/rows/`.
