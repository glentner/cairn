# Review: object-storage

## Cycle 1: blind, at 4b7548c (2026-12-02)

One fresh reviewer worked from the GOAL, the rubric (without Verdict & loop), the mutation
guide and the spec-excluded diff. It ran the gate, drove the real program in a throwaway
environment, signed 12 captured requests again with botocore, and planted 36 mutants. Evidence
is in `.local/review1/`.

**Verdict: changes requested.**

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | HIGH, CONFIRMED | `src/cairn/backup.py:131-136` | The catch-up sends every good backup on disk that the bucket lacks, oldest first. A backup that names a blob the sweep has since removed fails the whole copy, on every later run, until it rotates out. Meanwhile nothing reaches the bucket. Reached with default settings (`probes/test_probe_wedge_default.py`). |
| F2 | MEDIUM, CONFIRMED | `src/cairn/backup.py:99-101` | Two runs at once: A's catch-up sends B's backup, then B finds its own name in the bucket, refuses, and records a failed copy. Admin shows the failure while both backups are in the bucket (`probes/test_probe_concurrent.py`). |
| F3 | MEDIUM, CONFIRMED | `src/cairn/web/routes/admin.py:131-136` | The last copy is read from the newest `ok = 1` run. A pre-migration backup is that run and has no copy, so after every migration the line drops the last copy's time and result. Mutant M33 survives. |
| F4 | LOW, CONFIRMED | `src/cairn/cli/data.py:473-476` | `cairn backups` lists nothing when the bucket is unreachable, though the disk's backups are what the operator needs then. |
| F5 | LOW, CONFIRMED | (tests) | Nothing pins the copy running after retention. Mutant M09 moves it before retention and survives. |

**Requirements.** R1, R2, R6, R8 and R9 met. R3 met on the common path. R4 not met (F1, F2).
R5 partly met (F3). R7 met, with F4 on failure. Invariants 3 and 5 held. No scope creep.

**Signing.** The 12 requests match botocore's signatures and path encoding. The wrong-secret
control is caught.

**Observations, not findings:**
- M12 (fetch without its own check) needs a corrupted object Cairn can't produce: hardening, out
  of Scope.
- M23–M25 are equivalent on reachable input.
- M31 is a wording difference.
- `bucket.py` holds the secret and the no-delete property, so it joins the high-blast-radius
  list (R1 below).

## Foreman ruling (2026-12-02)

F1 and F2 are two findings of one class, both caused by the catch-up of older backups, which was
the foreman's own build-time ruling. By the 2026-12-02 decision, a second finding of a class is
fixed by construction, not patched. Two patches were offered (skip a backup that names a missing
file; drop the refusal), but either leaves the class in place.

The construction is to go back to the plan's option (a), recorded as GOAL Q (review):
- Each good run sends the files its own backup names that the bucket lacks, then that backup.
- A backup whose own copy failed is superseded by the next good one.
- A run whose backup is already in the bucket skips it, so the refusal goes.

This removes the catch-up loop, the `ok` query and the refusal, and with them F1 and F2.

The other findings are fixed:
- F3: the last copy is read from the newest run with `copy_finished_at` set.
- F4: `cairn backups` prints the disk's backups, then the bucket's error, and exits 1.
- F5: a test pins that the copy runs after retention.

`bucket.py` joins AGENTS.md's high-blast-radius list.

## Review cycle 2: changes requested (2026-12-02)

A fresh blind pass over the full spec-excluded diff at 3339fe1. The reviewer drove the real
program against an independent S3 server (moto) and the fake, checked 15 signatures against
botocore (15/15 match) and planted 27 mutants (21 killed). Evidence is in `.local/review2/`.
Cycle 1's F1–F5 hold as fixed: each is pinned by the test R1 names, and its mutant is killed.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F6 | MEDIUM, CONFIRMED | `AGENTS.md` § Invariants 5 | `backups/.copy.lock` is what keeps R6 true when two runs copy at once (M4 is killed by the two-runs test), but the operating manual never says that copies take turns or names the lock. |
| F7 | MEDIUM, PLAUSIBLE | `docs/deploy.md` (R9) | "Leave the provider's encryption at rest on (it is on by default on the ones above)" claims a default for every provider listed. It is not true of them all, and the copies hold password hashes. |
| F8 | LOW, CONFIRMED (forced timing) | `src/cairn/backup.py` `run()` | With `CAIRN_BACKUP_KEEP=1` and two runs at once, the newer run prunes the older run's backup before it copies. The older run records a failed copy, and Admin can show "failed" while the newest backup is in the bucket. |
| F9 | LOW, CONFIRMED | (tests) | Surviving mutants pin gaps in stated behaviour. M19: a non-bucket error during a copy, such as a file swept mid-copy, is still recorded and never raises. M23: restore fetches only the files `files/` lacks (R8). M27: a copy sends only the files its own backup names (Q (review)). M21: an empty `CAIRN_BUCKET_REGION=` falls back to the default, which is computed in two places. |

**Not findings:**
- M9 (fetch without its own check) needs a tampered bucket object; it is hardening.
- M22 is the wording of a warning.

## Foreman ruling (2026-12-02)

F8 is a second finding of cycle 1's class: two runs at once produce a false failure. The fix is
by construction. With a bucket set, a whole run (backup, retention, copy) holds the host's
lock, so runs take turns and no run prunes another's backup before it copies. Without a bucket
nothing changes (R1): no lock is taken and no lock file is made. That also closes F6's subject.
AGENTS.md § Invariants 5 says that runs take turns under `backups/.copy.lock` when a bucket is
set.

The remaining findings are fixed:
- F7: the docs stop asserting providers' defaults. They tell the operator to check that the
  provider encrypts at rest and to turn it on where it isn't the default.
- F9: a test for each of M19, M23 and M27. M21 gets a test, and the default lives in one place.

Cycle 3 is scoped to verifying R2's remediation. The foreman reruns cycle 1's and cycle 2's
probes, the gate and the mutants named here.

## Review cycle 3: approved (2026-12-02)

Scoped to verifying R2's remediation, as the cycle 2 ruling set. The foreman ran it at a05f7ca.

- **Cycle 1's probes** (`.local/review1/probes/`):
  - the wedge probes, at default settings and with keep=60, and the Admin and prune probe all pass: a later good run reaches the bucket, and the last copy stays in view.
  - The concurrent probe stops at its own barrier, because its precondition (two runs both recorded good before either copies) can no longer happen: with a bucket set, runs take turns whole. The same holds for cycle 2's `probe_race.py`.
  - The behaviour both probes aimed at is pinned by `test_copy_two_runs_at_once_keeping_one_both_copy` and `test_copy_back_up_now_waits_for_the_scheduler`, which fail on 3339fe1.
- **Cycle 2's findings:**
  - F6: AGENTS.md § Invariants 5 now names the lock.
  - F7: `docs/deploy.md` names no provider's default.
  - F8: the whole run holds the lock when a bucket is set; with none, no lock is taken and no file is made, which the no-bucket test asserts.
  - F9: M4, M19, M21, M23 and M27, each run again on the final tree, are all killed (`.local/object-storage/r2mut/results.txt`).
- **Gate at a05f7ca:** ruff and the format check are clean. pytest: `tests=5039`, 0 failures, 1 skip (`systemd-analyze`). `gate.sh hygiene` and `gate.sh docs` pass. The smoke passes all 18 steps.

**Left for a human, from P4:**
- the Admin line at phone and desktop widths;
- the restore drill read as an operator;
- a first copy against a real S3 service.

These go to the first deployment.

Verdict: approved.
