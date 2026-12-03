---
slug: migration-backup-kept
title: Keep the backup taken before a migration
kind: fix
appetite: small
status: in_review
branch: fix/migration-backup-kept
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Retention keeps every backup taken before a migration and counts only the others
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -q tests/test_backup_retention.py tests/test_foundation.py tests/test_bucket.py tests/test_field_activity.py tests/test_team_field.py && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
- id: P2
  name: cairn backups and Admin → System mark the kept backups
  status: done
  satisfies:
  - R4
  - R5
  - R6
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
review:
  last_reviewed_commit: 8da8ffe25cc60d452fb0aae237f9bc16392dfa28
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Keep the backup taken before a migration

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/migration-backup-kept/TECH.md`);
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
  § 8, § 9); that is the curated footgun checklist.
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

## Phase P1 — Retention keeps every backup taken before a migration and counts only the others
**Satisfies:** R1, R2, R3, R6 · **Depends on:** —
**Goal:** after an upgrade, the backup `migrate` took survives any number of ordinary runs and
restores; `backup_keep` counts ordinary backups only; the docs and § Invariants say so.

- [x] Write `tests/test_backup_retention.py` first and run it on the unchanged tree:
      - an upgrade: a database built to the previous schema version (the shipped migrations but
        the last, as `tests/test_bucket.py`'s pre-migration test builds one), holding a team row,
        migrated by `cairn init` (the `cairn`/`environment` helpers in `tests/test_bucket.py`),
        then `keep + 1` ordinary runs at `keep = 2`: the `*-pre-v{last}.db` file is still on disk,
        the newest two ordinary backups are the only ordinary ones left, `cairn backups` lists the
        pre-migration name, and `cairn restore <that name>` into a fresh data directory brings the
        team row back. Red on base: the pre-migration file is gone.
      - earlier releases' files: a `backups/` seeded with `…Z-pre-v6.db`, `…Z-pre-v7-2.db` (the
        collision form), a third pre-migration name, and ordinary `…Z.db` / `…Z-2.db` files, then
        ordinary runs at `keep = 2`: every pre-migration file stays and exactly the two newest
        ordinary ones stay. Red on base.
      - `backup.before` over names: ordinary (`…Z.db`, `…Z-2.db`) → `None`; `…Z-pre-v9.db` → 9;
        `…Z-pre-v12-3.db` → 12; `cairn.db`, `notes-pre-v9.db`, `…Z-pre-vX.db` → `None`. Red on
        base (no such function).
      Keep the red run's output in `.local/migration-backup-kept/red-p1.log`.
- [x] `src/cairn/backup.py`: the name pattern and `before(name) -> int | None`; a `before`
      property on `BackupFile`; `prune` slices only the ordinary backups. Module docstring: one
      sentence on what retention keeps. Comment in `prune` says why (a pre-migration backup is the
      way back from a migration noticed late, and an operator removes it by hand).
- [x] `src/cairn/db/migrate.py` module docstring: the backup it writes is kept by retention.
- [x] `AGENTS.md` § 5: a bullet stating the retention rule (`backup_keep` counts the scheduler's,
      Back up now's and `cairn backup`'s backups; one taken before a migration, named
      `<stamp>-pre-v{N}.db`, is never counted or deleted, and leaves only by hand). § 3's "(keep
      that backup)" points to § 5.
- [x] `README.md` and `docs/deploy.md` `CAIRN_BACKUP_KEEP` rows; `docs/deploy.md`'s start-up note
      ("On start the app applies any new migrations…"): the backup is kept until deleted by hand
      from `backups/`, and is named `…-pre-v{N}.db`.
- [x] Gate green; existing pre-migration tests (`test_field_activity.py`, `test_team_field.py`,
      `test_bucket.py`'s) unchanged and green.
- **Verify:** the frontmatter `verify:` (ruff, the backup and pre-migration test files, the
  spec-id check on added lines).
- **Touches:** `src/cairn/backup.py`, `src/cairn/db/migrate.py`, `tests/test_backup_retention.py`,
  `AGENTS.md`, `README.md`, `docs/deploy.md`.

## Phase P2 — cairn backups and Admin → System mark the kept backups
**Satisfies:** R4, R5, R6 · **Depends on:** P1
**Goal:** an operator tells a kept pre-migration backup from an ordinary one at a glance in
`cairn backups` and Admin → System, and Admin's retention line says those are kept apart.

- [x] Tests first, in `tests/test_backup_retention.py`, red on the P1 tree:
      - `cairn backups` with no bucket: an ordinary line is exactly `name  size` as before; a
        pre-migration line ends `  kept: taken before migrating to v{N}`.
      - `cairn backups` with the fake bucket: the pre-migration line's columns are its name, size,
        `disk`, then the mark; ordinary lines unchanged.
      - Admin → System (the `signed_in_admin` helper in `tests/test_bucket.py`): the page shows
        `Kept: taken before migrating to v{N}` in the pre-migration backup's row only, and the
        retention sentence names backups taken before a migration as kept apart from the newest
        N; Back up now's fragment shows the same mark.
      Keep the red run in `.local/migration-backup-kept/red-p2.log`.
- [x] `src/cairn/cli/data.py` `Backups.run`: the suffix from `backup.before(name)` on every line
      it prints (disk-only, bucket, and bucket-down branches); help text says what the mark means.
- [x] `src/cairn/web/templates/admin/backups.html`: the mark under the file name;
      `admin/system.html`: the retention sentence.
- [x] `docs/deploy.md`: one line that `cairn backups` and Admin → System mark these backups.
- [x] For a human: Admin → System at a phone width; the mark wraps under the name and the size
      column stays readable (the smoke's `09-backup` screenshot is at desk width). Looked at
      2026-12-03 at 393 px: the mark wraps on its own line under the name, the size row unmoved.
- [x] Deferral ledger: walk P1 and P2's bodies and commit bodies (after the plan commit) for
      "defer", "later", "follow-up", "known limitation", "not fixed here"; each must name an
      `issues/` seed with a `ROADMAP.md` entry. None is expected.
- **Verify:** the frontmatter `verify:` (the profile's full verify, the smoke under the shared
  smokelock, and the spec-id check). Smoke step 9 (Back up now, then restore) must pass.
- **Touches:** `src/cairn/cli/data.py`, `src/cairn/web/templates/admin/backups.html`,
  `src/cairn/web/templates/admin/system.html`, `tests/test_backup_retention.py`, `docs/deploy.md`.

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
