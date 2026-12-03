---
slug: backup-same-second-race
title: Two backups in the same second each get their own file
kind: fix
appetite: small
status: in_review
branch: fix/backup-same-second-race
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Every backup run on a host takes turns under one lock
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
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && ! grep -q 'no lock is taken' AGENTS.md && grep -q 'bucket or not' AGENTS.md && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
review:
  last_reviewed_commit: a9eb2102bfb0d46595a7b38e99b623ee771b0e83
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Two backups in the same second each get their own file

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/backup-same-second-race/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean path).

## Frontmatter field reference

As the factory's `TECH.md` template: top `status` `planned | in_progress | blocked | in_review |
done`; phase `status` `pending | in_progress | done | blocked`; `satisfies` the GOAL R-IDs a
phase delivers; `depends_on`; `parallel` (`false` for the coupled core); `hammerable` (`false`:
never cut); `hill`; `attempts` (the circuit breaker); `verify` the exact gate; `review.cycle`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (§ 3, § 5,
  § 9); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- Gates: the last step of each `verify:` reads the cycle's added lines under `src/` and `tests/`
  (`git diff --merge-base origin/main -U0`) and fails on any `\b[RPQ][0-9]+\b`: no spec ids in
  code or test names. Stage new files before it runs (code-build Step 6 on staging).

---

## Phase P1 — Every backup run on a host takes turns under one lock
**Satisfies:** R1, R2, R3, R4, R5 · **Depends on:** —
**Goal:** two backup runs on one host that start together, with or without a bucket, the backup
taken before a migration included, each end with a good backup of their own, because every run
takes the one lock bucket runs take today.

- [x] Tests first: `tests/test_backup_together.py` as PLAN § 6 lists them (the fixed clock on
      `backup.datetime`; the barrier on `backup._record_start`, 1 s, broken barrier ignored; one
      helper for two runs at once; the six tests). Show them red on the base `src/` for the
      reasons PLAN § 6 gives (R2's guard green), output under `.local/`.
- [x] `src/cairn/backup.py`, `run`: drop the `bucket is None` early return so the lock wraps
      every `_run`; rewrite the comment above it; one sentence in the module docstring (PLAN § 2).
- [x] `tests/test_bucket.py`, `test_no_bucket_no_connection`: remove the "no bucket, no lock"
      assertion; the test keeps its no-connection point.
- [x] `AGENTS.md` § Invariants 5: rewrite the last bullet as PLAN § 2 words it. The gate checks
      that the phrase `no lock is taken` is gone and the phrase `bucket or not` is present. R5 is
      met by this committed text, so the orchestrator grades it with the reviewer's read.
- [x] Deferral ledger: walk this phase's body and its commit body for "do not fix here", "known
      limitation" and "follow-up"; each needs an `issues/` file and a `ROADMAP.md` entry. (The
      concurrent-migrate seed is the foreman's, filed outside this cycle.)
- **Verify:** the frontmatter `verify:` (the profile's full verify, the smoke under the shared
  smoke lock as the build brief says, the two `AGENTS.md` phrase checks, the spec-id scan).
- **Touches:** `src/cairn/backup.py`, `tests/test_backup_together.py`, `tests/test_bucket.py`,
  `AGENTS.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[fix]` commit; stop and report.
