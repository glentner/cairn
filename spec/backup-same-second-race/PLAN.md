# PLAN — Two backups in the same second each get their own file

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean path (`kind: fix`,
> `appetite: small`, `skip research`): no `research/`.

## 1. Summary

Every backup run on a host takes the exclusive lock on `backups/.copy.lock` that bucket runs take
today, bucket or not (Q1, Q2). `backup.run` loses its `bucket is None` branch, so the scheduler,
*Back up now*, `cairn backup` and the backup `migrate` takes before migrating all take turns,
each whole, and a second run names its file after the first's is on disk. The change is a
deletion in one function plus the § Invariants 5 text, and the tests that would have caught it.

## 2. Design

`src/cairn/backup.py`, `run`:

- Drop the early return for `bucket is None`. The `with (directory / ".copy.lock").open("a")`
  block and its `fcntl.flock(lock, fcntl.LOCK_EX)` then wrap `_run` for every call, with the
  bucket passed through as it is (`None` or a bucket). `_run`, `_new_name`, `prune` and the copy
  are unchanged.
- Rewrite the comment above the lock: runs on a host take turns, each whole, so a second run
  names its file after the first's is on disk; with a bucket, that is also what keeps one run
  from pruning another's backup before it is copied, and a file two runs both lack from being put
  twice.
- The module docstring gains one sentence saying runs on a host take turns under one lock.
- The lock file keeps its name. `.copy.lock` is already named in § Invariants 5 and sits on
  every bucket host; a new name would leave the old file behind on those hosts and open an
  upgrade window in which an old and a new process lock different files. The name is wrong only
  in its word "copy", and the invariant says what it guards.

`src/cairn/db/migrate.py` is unchanged: `migrate` already calls `backup.run` (without a bucket),
so its backup takes the lock with no edit (Q2). No caller holds the lock when it calls `run`:
`migrate` runs in the app's lifespan before the scheduler starts, and in each CLI command
before any backup it makes, so the new wait can't deadlock a process against itself.

`flock` locks belong to an open file description, so two threads that each open the file
exclude each other just as two processes do. The bucket path's thread test (`at_once`) already
relies on that.

`AGENTS.md` § Invariants 5: the last bullet's opening becomes "Runs on a host take turns, each
whole (backup, retention, copy), under an exclusive lock on `backups/.copy.lock`, bucket or not,
the backup `migrate.py` takes before migrating included", followed by what the lock buys: a
second run in one second names its file after the first's; with a bucket, no file is put twice
and no run prunes another's backup before it is copied. "With no bucket, no lock is taken and no
lock file is made" goes.

`tests/test_bucket.py`, `test_no_bucket_no_connection`: its "no bucket, no lock" assertion is
the reversed rule (Q1) and is removed; the test keeps its point, that no bucket means no
connection.

### Design fit

- **Seam:** `backup.run`, the one entry every backup takes, and the lock the bucket path already
  holds there.
- **Adds:** nothing new: the existing rule "runs take turns under one lock" loses its condition.
- **Cost:** about −2 production lines in `src/` (the branch goes; the comment is rewritten at
  its length; one docstring sentence). Tests and spec apart.
- **Case analyses:** one removed (bucket or not, at the lock); none grown.
- **Deleted:** the no-bucket bypass of the lock.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | The lock around every `_run`: the second run waits, then `_new_name` sees the first's file and gives `-2`. Tests: two runs at once without a bucket; a run waits while another holder (its own file handle) has the lock. |
| R2 | Unchanged bucket path. Test: two runs at once with a bucket and the same reason, both copied. |
| R3 | `migrate` → `backup.run` → the lock. Tests: two `pre-v{N}` runs at once; `migrate` waits while the lock is held, then takes its backup. |
| R4 | Runs are whole under the lock, so a failing run removes only its own `.partial`. Test: one run of two fails its check; the other's backup is good and on disk. |
| R5 | `AGENTS.md` § Invariants 5, rewritten as above. |

## 3. Invariant gate (AGENTS.md constitution check)

Gate #1 (pre-design): § 5 (Backups) and § 3 (migrate.py's backup before migrating) are touched;
`src/cairn/backup.py` is on the high-blast-radius list (human gate), `migrate.py` is read, not
changed. The intent is sane against both: it makes a § 5 run whole in more cases and changes no
backup's content, name, check or retention. § 9 (tests): the new tests use pytest's per-test
data directories only.

Gate #2 (post-design):

- **§ 5, a backup is `VACUUM INTO` a `.partial`, `quick_check`, rename; a failed run removes
  its partial file and keeps every good backup.** Unchanged steps; under the lock a failed run's
  partial is its own, so "keeps every good backup" now holds for two runs at once (R4).
- **§ 5, retention.** Unchanged; `prune` runs inside the same lock as before for bucket runs,
  now for all runs. The `pre-v{N}` backups stay out of the count (`before`), so two of them
  both survive (R3).
- **§ 5, the bucket copy and the lock.** Rewritten by R5, as ruled (Q1, Q2). The guarantees the
  lock gave bucket runs are unchanged.
- **§ 3, the automatic backup before migrating.** Still taken, still before any migration;
  start-up may now wait for a run already in progress on the host (accepted at Q2).
- **§ 3, nothing slow inside a write.** The lock is held outside `db.write()`; `_run`'s writes
  (`_record_start`, `_record_finish`, `PRAGMA optimize`) are short and unchanged.
- **One process, one host** (What this is). `flock` on the host's own `backups/` is the scope;
  two hosts on one directory stay a non-goal.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| —         | —         | — |

## 4. Rabbit holes (resolved)

- **Which second the test runs in.** The race needs both names to start with one stamp; real
  clocks straddle a second now and then. The tests pin `backup.datetime` to a fixed instant (a
  `datetime` subclass whose `now` is fixed), which `_new_name` alone reads during a run; the
  scheduler's and `restore`'s uses aren't on the run's path.
- **Forcing the overlap.** Two threads released together usually race on the base (20 of 20
  pairs in the shaping reproduction), but "usually" is not a test. The tests wrap
  `backup._record_start`, the step right after the name is picked and before anything is
  written, with a two-party barrier (timeout 1 s, broken barrier ignored), the pattern of
  `at_once` in `tests/test_bucket.py`. On the base both runs have picked one name before either
  writes, every time. Under the lock the first run waits out the timeout holding the lock, then
  finishes, and the second names its file after it. One pair per test, about 1 s each.
- **Adversarial pass** (a fresh read of GOAL and this design, as a reviewer: could each R-ID's
  check pass while two runs still race?):
  1. *An in-process lock* (a `threading.Lock`) passes every two-thread test while `cairn backup`
     and the server still race across processes. Closed: a test opens `backups/.copy.lock` on
     its own file handle, `flock`s it, starts a run on a thread, and asserts the run is still
     waiting after 0.5 s with nothing new in `backups/` and no `backup_run` row; once the test
     lets go, the run finishes good. Only a file lock on that path passes it, and a file lock
     held through another handle is exactly what another process holds.
  2. *A lock around the name alone*, let go before the copy is written, leaves the window
     between naming and `VACUUM INTO` open. Closed by where the barrier sits: on
     `_record_start`, after the name and before the first write, so such a lock is already let
     go when both runs meet, both hold one name, and the R1 test fails.
  3. *The migration's backup bypassing the lock* (say `migrate` calling `_run`) passes R3's
     test if that test only calls `backup.run` with `reason="pre-v{N}"`. Closed: a test holds
     the lock as in (1) and runs `migrate` on a database one version behind (the
     `test_backup_retention._older` helper); it must wait, then take its `pre-v{N}` backup once
     the lock is free.
  4. *A name that can't repeat instead of a lock* (microseconds, a random suffix) passes R1, R3
     and R4. That is a design the ruling chose against, not a race; the held-lock tests (1, 3)
     fail it, so build can't drift there unnoticed.
  5. *A non-blocking try that gives up* (`LOCK_NB`, then skip or fail) passes nothing: the
     held-lock test asserts the run waits and then ends good, and R1 asserts no run fails.
  6. *R2 can't be red on the base*: the bucket path already holds the lock. It is a regression
     guard, and says so.
  7. *R5 is prose.* The gate checks the old sentence is gone (`no lock is taken`) and the new
     rule names "bucket or not"; the reviewer reads the rest.

  No hole is left open that a test in this plan doesn't close.

## 5. Risks & open questions

- *Back up now* already blocks its request while a bucket run holds the lock; without a bucket
  it now can too, for the length of a scheduled run (seconds at this scale). Accepted by Q1.
- A start-up that needs a migration waits behind a `cairn backup` in progress on the host.
  Accepted by Q2.
- A filesystem without working `flock` (some network mounts) would let runs overlap as they do
  today without a bucket. Two hosts on one directory are a non-goal, and bucket hosts already
  depend on it.
- Two processes migrating one database at once is a separate question (GOAL non-goal; the
  foreman holds a seed draft).

## 6. Verification strategy

New `tests/test_backup_together.py` (named for what it checks): the frozen clock and the barrier
as above, one helper that runs two `backup.run` calls on threads and returns each one's path or
exception, and these tests:

- two runs at once without a bucket each end good (R1): both return, two different files, each
  passes `backup.check`, both `backup_run` rows `ok = 1`, no `.partial` left;
- two runs at once with a bucket, the same reason, each end good and copied (R2; the `fake`
  bucket fixture from `tests/test_bucket.py`);
- two `pre-v{N}` runs at once (as `migrate` calls them, `check_blobs=False`) each end good, both
  read as taken before version N by `backup.listing`, and both survive `prune(…, keep=0)` (R3);
- one of two runs fails its check (a wrapped `backup.check` that raises on one named thread);
  the other's backup is good and on disk (R4);
- a run waits while the lock is held on another handle, then ends good (R1, adversarial 1);
- `migrate` waits while the lock is held, then takes its `pre-v{N}` backup (R3, Q2,
  adversarial 3).

Red on the base: the R1, R3 and R4 tests fail with "table user already exists" or a missing
`.partial` at the rename; the two held-lock tests fail because the run finishes while the lock
is held. R2 passes on the base (a guard). The builder shows each with the tests applied to the
base `src/` and keeps the output under `.local/`.

The gate is the profile's `verify` (the full suite, then the smoke under the smoke lock, since
step 9 backs up), plus `! grep -q 'no lock is taken' AGENTS.md`, `grep -q 'bucket or not'
AGENTS.md`, and the spec-id scan of added lines under `src` and `tests`.

What no gate can see: nothing a person must look at. The change shows no new UI; *Back up now*
answering a little later while a scheduled run finishes is the only visible difference.

---

*Backing research: none (lean path).*
