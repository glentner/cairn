---
status: adopted:backup-same-second-race
kind: fix
appetite: small
lane: public
---

# Two backup runs in the same second collide on one name

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`backup.run` names a backup by the second it starts (`_new_name` in `src/cairn/backup.py`), and a
second backup in the same second gets `-2` because the first one's file is already there. Two
runs that start together, without a bucket, both look before either has written: they pick the
same name and `VACUUM INTO` the same partial file, and the second fails with "table user already
exists". *Back up now* landing in the same second as a scheduled run is enough. With a bucket
set, runs on a host take turns under `.copy.lock`, so the second sees the first's file.

## Why it was deferred

Found while building `object-storage` (#24), 2026-12-02. The naming is older than that cycle, and
its fix is outside the cycle's GOAL. Backups are a human-gate path (§ Invariants 5).

## Outcome / vision

Two runs in the same second each produce a good backup, or the second waits for the first. One
rule, by construction (a lock, or a name that can't repeat), not a retry.

## Sketch of the acceptance criteria

- **R1** — WHEN two backup runs start in the same second, with or without a bucket, each SHALL
  end with a good backup of its own, or the second SHALL wait for the first.

## Notes

- `object-storage`'s thread test (`tests/test_bucket.py`, `at_once`) avoids the clash by giving
  each run a reason, which goes into the name.
- The bucket's lock already makes runs take turns; whether to take it without a bucket too is
  for shaping.
