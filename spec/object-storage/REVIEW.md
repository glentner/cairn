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
