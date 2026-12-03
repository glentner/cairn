---
slug: concurrent-migrate
title: Apply each migration once when two processes start together
kind: fix
appetite: small
status: in_review
branch: fix/concurrent-migrate
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Every process opens and migrates the database in its own turn
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && grep -q 'cairn.db.lock' AGENTS.md && grep -q 'cairn.db.lock' docs/deploy.md && grep -q 'open_and_migrate' AGENTS.md && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
- id: R1
  name: 'Review cycle 1 remediation: the lock opens read-only, open_and_migrate refuses an open database, one waiting line'
  status: done
  satisfies:
  - R1
  - R4
  - R5
  - R6
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && grep -q 'cairn.db.lock' AGENTS.md && grep -q 'cairn.db.lock' docs/deploy.md && grep -q 'open_and_migrate' AGENTS.md && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
review:
  last_reviewed_commit: 958c886588cd5553368cb2a1be08251943f21952
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Apply each migration once when two processes start together

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/concurrent-migrate/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean plan).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (§ 3, § 5,
  § 9; § 4 by path only); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**. Here: § Invariants
  (a design change) and `docs/deploy.md` / `docs/architecture.md` (user-visible: the lock file and
  the waiting line) ride in P1's commit.

---

## Phase P1 — Every process opens and migrates the database in its own turn
**Satisfies:** R1, R2, R3, R4, R5, R6 · **Depends on:** —
**Goal:** one function, `open_and_migrate`, holds an exclusive lock on `cairn.db.lock` from
before the database is opened until its last migration commits; every entry point starts through
it; deterministic tests pin the behaviour and the construction.

- [x] Tests first (`tests/test_migrate_together.py`, PLAN § 6 items 1–4). Import nothing new at
  module level, so on base each test fails for its own reason. Show them red on base: the waves
  with no waiting line, the construction test with no `open_and_migrate`, the source rule with
  the five callers on `migrate`. Evidence goes in `.local/concurrent-migrate/`.
- [x] Behaviour red on base: rerun `.local/concurrent-migrate/repro.py` on base and record the
  failure counts. After the fix, rerun it the same way and record zero failures.
- [x] `src/cairn/db/migrate.py`: `open_and_migrate` and `_turn` (PLAN § 2). The module docstring
  and `migrate()`'s docstring say who calls what.
- [x] Callers: `src/cairn/web/__init__.py` (lifespan), `src/cairn/cli/data.py` (`Init`,
  `Restore`), `src/cairn/cli/doors.py` (`make_door`), `src/cairn/cli/fixtures.py`. Use
  `contextlib.closing` where a `with Database(…)` opened early.
- [x] `AGENTS.md` § 3: one bullet naming `open_and_migrate`, `cairn.db.lock`, the wait and its
  log line, "nothing else in `src/` calls `migrate()`" and the test that holds it, POSIX only.
  § 5's lock bullet: the migration's turn is taken first, `.copy.lock` inside it. The gate greps
  `cairn.db.lock` and `open_and_migrate` in `AGENTS.md`.
- [x] `docs/deploy.md`: the volume's contents name `cairn.db.lock`; the start-up note says a
  command run beside the app takes turns with it. `docs/architecture.md`: the schema-changes
  paragraph says the same in one sentence. The gate greps `cairn.db.lock` in `docs/deploy.md`.
- [x] Mutants (PLAN § 4, adversarial pass items 1–5 and 7): plant each, confirm it landed,
  confirm red, restore with `cp` and `cmp`. Record them in `.local/concurrent-migrate/mutants.log`.
- [x] Suite time against base (`--junitxml`), reported.
- [x] Deferral ledger: walk this file and PLAN for "defer", "later", "follow-up", "not fixed
  here", "known limitation", and confirm each has an `issues/` + `ROADMAP.md` pair (expected:
  none; PLAN § 5's `cairn backup` note is accepted, not deferred).
- **Amendment (build, 2026-12-03):** the construction probe asks for `LOCK_SH|LOCK_NB`, not
  `LOCK_EX`: the first mutant sweep showed a shared-lock mutant surviving (PLAN § 4 item 2,
  amended). The base's behaviour red is the shaping repro's logs (`src/` was unchanged from
  `abea868` when the tests went red); rerun after the fix the same way. Deferral ledger: no
  deferrals (PLAN § 5's `cairn backup` note is accepted, not deferred).
- **Verify:** the frontmatter `verify:`: the profile's verify (the smoke run alone under the
  foreman's `smokelock.py`, per the build brief), then greps for the documented lock name and
  for spec ids in added `src`/`tests` lines. Stage new files by path before running it
  (code-build Step 6).
- **Touches:** `src/cairn/db/migrate.py`, `src/cairn/web/__init__.py`, `src/cairn/cli/data.py`,
  `src/cairn/cli/doors.py`, `src/cairn/cli/fixtures.py`, `tests/test_migrate_together.py`,
  `AGENTS.md`, `docs/deploy.md`, `docs/architecture.md`.


## Phase R1 — Review cycle 1 remediation
**Satisfies:** R1, R4, R5, R6 · **Depends on:** P1
**Goal:** the findings of `REVIEW.md` cycle 1, as the foreman ruled them (2026-12-03).

- [x] Merge `origin/main` (53e6290) first, signed (`3f966d6`).
- [x] **F2:** `_turn` opens the lock read-only, creating it if missing
  (`os.open(path, O_RDONLY | O_CREAT, 0o644)`): `flock` needs no write access. A test makes the
  lock file 0444, holds it, and shows a real `cairn init` waiting, then migrating once released.
  Red on 958c886.
- [x] **F3:** `open_and_migrate(db, backups)` refuses a `db` that is already open, at once and
  naming the rule (`Database.is_open`). Every caller's path (app, `init`, `invite`, `reset`,
  `restore`, `fixtures`) runs in the suite, so an open-first edit at any of them fails it. The
  source rule forbids importing `migrate` (the function, or the module) outside
  `db/migrate.py`, by name or alias, on the parse tree, and still counts the entry points. Show
  the reviewer's `restore-alias-bypass`, `restore-with`, `doors-with` and `fixtures-with`
  mutants killed.
- [x] **F1:** each waiter logs the waiting line exactly once, and a process that found the lock
  free logs none. Show `log-twice` and `log-always` killed.
- [x] `docs/deploy.md`: a service waiting its turn stops once that turn ends. `AGENTS.md` § 3:
  the refusal and the import rule.
- [x] Gate (the frontmatter `verify:`, P1's, the smoke alone under `smokelock.py`); suite time
  against base.
- [x] Deferral ledger, as P1's.
- **Amendment (2026-12-03, the foreman's ruling on R1):** `REVIEW.md` ruled that
  `open_and_migrate` "takes the database's path, opens it inside the lock and returns it open".
  This ruling narrows that: it keeps taking an unopened `Database`, so the app's ownership of
  its Database in `src/cairn/web/__init__.py` doesn't change, and raises at once if the
  `Database` is already open. Open-first edits stay expressible but fail on first run, and the
  suite exercises every caller. `init`'s output is unchanged.
- **Build notes (2026-12-03):** the new tests ran against 958c886's `src/`: the refusal and
  the 0444 lock file went red (no raise; `PermissionError` opening the lock), the rest green, as
  F1's code was already right. Ten mutants planted, all killed (`restore-alias-bypass` by the
  import rule; `restore-with`, `fixtures-with` by the refusal; `log-twice`, `log-always` by the
  counts). Deferral ledger: none.
- **Touches:** `src/cairn/db/migrate.py`, `src/cairn/db/__init__.py` (`is_open`),
  `tests/test_migrate_together.py`, `AGENTS.md`, `docs/deploy.md`.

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
