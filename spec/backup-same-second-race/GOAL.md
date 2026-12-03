# GOAL — Two backups in the same second each get their own file

> **Origin spec.** The *what* and *why*, the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Edit requirements here; do **not** silently drift them during build.

- **slug:** backup-same-second-race
- **kind:** fix
- **appetite:** small

## Problem

A backup is named by the second it starts (`_new_name`, `src/cairn/backup.py:247`): a second
backup in the same second gets `-2`, because it sees the first one's file. Without a bucket,
nothing makes two runs take turns (`backup.run`, `src/cairn/backup.py:95–96`), so two that start
together both look before either has written. They pick the same name and `VACUUM INTO` the same
`.partial` file. One fails with "table user already exists"; and since a failed run removes its
partial file, the other can lose its backup too, failing at the rename. *Back up now* landing in
the same second as a scheduled run is enough, as is `cairn backup` run beside the server.

Reproduced on `origin/main` (1e0a50d): two no-bucket runs on threads, released together, 20
pairs out of 20 had a failed run, and in one pair both failed. A backup that quietly fails is
the failure this path exists to prevent (§ Invariants 5, a human-gate path).

With a bucket set, runs on a host already take turns, each whole, under an exclusive lock on
`backups/.copy.lock` (`object-storage`, #24), so the second sees the first's file. The defect is
**pre-existing**: the naming and the unlocked run date from the first commit, before the
factory.

The backups `migrate.py` takes before migrating (`migration-backup-kept`, #30) share the naming,
`<stamp>-pre-v{N}.db` and `-pre-v{N}-<n>` on a collision, and call `backup.run` without a bucket,
so two of them in one second race the same way.

## Outcome / vision

Two backup runs on one host that start together each end with a good backup, or the second waits
for the first and then makes its own. That holds by construction, by one rule an operator can
read in § Invariants 5, not by a retry that usually wins. Nothing else about a backup changes:
its name, its check, retention and the bucket copy behave as they do today.

## Acceptance criteria (the contract)

"Two runs at once" below means two backup runs on one host, started together, the first not yet
finished when the second starts: any pair of the scheduler, *Back up now* and `cairn backup`,
with the same reason (or none), so their names would start with the same stamp.

- **R1** — WHEN two runs at once are made without a bucket, each SHALL end with a good backup of
  its own: two backup files in `backups/`, each passing `PRAGMA quick_check`, each recorded as a
  good run, and neither run SHALL fail. *(Today one fails with "table user already exists", and
  sometimes both do.)*
- **R2** — WHEN two runs at once are made with a bucket set, each SHALL still end with a good
  backup of its own, copied to the bucket, as today.
- **R3** — WHEN two backups taken before a migration to the same version are made at once, each
  SHALL end as a good backup of its own, each still marked as taken before that migration
  (`cairn backups`, Admin → System) and kept by retention.
  [NEEDS CLARIFICATION: Q2, whether the backup taken before a migration follows the same rule]
- **R4** — IF one of two runs at once fails for a reason of its own (its copy fails
  `quick_check`), THEN the other run SHALL still end with its good backup, and no file the other
  run wrote SHALL be removed.
- **R5** — § Invariants 5 in `AGENTS.md` SHALL state the one rule that keeps two runs at once
  apart, for runs with and without a bucket, in place of "With no bucket, no lock is taken and no
  lock file is made" where the rule makes that sentence false.
  [NEEDS CLARIFICATION: Q1, which rule]

## Non-goals (no-gos)

- Two hosts writing one `backups/` directory (a shared mount). One process on one host is the
  design (`AGENTS.md`, What this is).
- Changing how a backup is named, checked, pruned or copied, beyond what keeping two runs apart
  needs. The `-<n>` suffix for a second backup in one second stays.
- Two processes migrating one database at once. Whether `migrate` itself is safe then is a
  separate question; R3 covers only the backups those migrations take.
- Making *Back up now* return before its run finishes, or showing that a run is waiting.

## Clarifications

- **Q1** [NEEDS CLARIFICATION: which rule keeps two runs at once apart?] — Options:
  - **(a) One lock for every run (Recommended).** Every backup run on a host takes the exclusive
    lock that bucket runs take today, bucket or not, so a second run waits for the first and then
    names its file after it. One rule, already proven on the bucket path; `_new_name` stays as
    it is. Cost: a host without a bucket gets a lock file in `backups/`, so § Invariants 5's
    "no lock is taken and no lock file is made" is reversed, and the assertion that pins it
    (`tests/test_bucket.py`, `test_no_bucket_no_connection`, "no bucket, no lock") changes with
    it. A second run waits for the length of the first, as bucket runs already do.
  - **(b) An exclusive create of the name, retried.** Each run claims its `.partial` with
    `O_EXCL` and moves to the next `-<n>` when the claim fails. No lock without a bucket, and
    runs without one overlap. Cost: two rules (the lock with a bucket, the claim for the name),
    and the retry is the loop the seed asked to avoid.
  - **(c) Both.** The lock for every run, and the exclusive claim as a second guard. Cost: two
    mechanisms for one property; the claim never fires while the lock holds.
- **Q2** [NEEDS CLARIFICATION: does the backup taken before a migration follow the same rule?]
  — Under Q1 (a), options:
  - **(a) Yes (Recommended).** The start-up backup takes the same lock. Nothing in the code
    stands in its way: `migrate` runs in the app's lifespan before the scheduler starts, and in
    the CLI before any backup the command makes, so no caller already holds the lock. Cost: a
    start-up that needs a migration waits for a run already in progress on the host (a
    `cairn backup` beside it).
  - **(b) No.** Its name cannot collide with an ordinary run's, since `-pre-v{N}` differs, only
    with another start-up's backup in the same second. R3 is dropped, and § Invariants 5 names
    the exception.

## Related materials

- Seed: [`issues/backup-same-second-race.md`](../../issues/backup-same-second-race.md)
- Source: `src/cairn/backup.py` (`run`, `_run`, `_new_name`, `prune`), `src/cairn/db/migrate.py`
  (`migrate`), the callers in `src/cairn/web/routes/admin.py` (*Back up now*), `src/cairn/cli/data.py`
  (`cairn backup`) and `src/cairn/web/__init__.py` (start-up).
- Tests: `tests/test_bucket.py` (`at_once`, which tells its two runs apart by reason to dodge
  this race; `test_no_bucket_no_connection`).
- Earlier contracts on these paths: `spec/object-storage/GOAL.md` (the lock for bucket runs),
  `spec/migration-backup-kept/GOAL.md` (R1–R6: the `-pre-v{N}` marking and retention, which R3
  keeps).
- § Invariants 5 (Backups), a human-gate path.
