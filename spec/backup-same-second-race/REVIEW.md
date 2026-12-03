# Review: backup-same-second-race

## Cycle 1: foreman-scoped, at a9eb210 (2026-12-03)

The change removes a two-line bypass: every backup run on a host now takes the lock that runs
with a bucket already took. Net production lines: 0 (+6 / −6, comments and a docstring sentence
included). Six new tests:
- they reproduce the race on base, deterministically, with the clock stopped and a barrier
  between choosing the name and the first write;
- 5 of the 6 fail on base, as planned.

Five planted mutants were killed:
- the bypass put back;
- an in-process lock;
- the `pre-v` run exempted;
- a lock around naming only;
- `migrate` skipping the lock.

Given that, the foreman reviewed the diff and re-ran the tests directly, instead of running a
blind pass.

**Re-run by the foreman.** `tests/test_backup_together.py` and `tests/test_bucket.py` pass. A
`git grep` for `.copy.lock` and "no lock" finds the rule only where it now holds: AGENTS.md § 5,
`backup.py`, and no stale wording in `docs/` or the README.

**Read of the diff.**
- **The lock:** `run` takes the same `flock` on `backups/.copy.lock` for every run. `flock`
  excludes across processes, so the scheduler, Back up now, `cairn backup` and the backup
  before a migration take turns.
- **The file name:** it is kept, so a host upgraded mid-run locks the same file from old and new
  code.
- **§ 5:** it states one rule.

**Requirements.** R1–R5 are shown by the six tests and the mutants. The gate was green: pytest
5,106, and the smoke's 21 steps including step 9's backup.

**Verdict: approved.**
