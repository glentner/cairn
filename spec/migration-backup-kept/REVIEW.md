# Review: migration-backup-kept

## Cycle 1: blind, at 1f91f59 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against 9946ec8, with `spec/` excluded.

It ran the gate and the full smoke: 21 steps, green, and step 9 backed up and restored. It drove
the real CLI and server on throwaway data. The cases:
- names from earlier releases and same-second collisions;
- look-alike names;
- `keep` set to 0 and to 1;
- a bucket that works and one that is unreachable;
- a real v11 → v12 upgrade, then restores;
- Admin → System at 1440 and 375 px.

It planted 16 mutants; 13 were killed. Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | LOW, CONFIRMED | `src/cairn/cli/data.py:87`, `tests/test_bucket.py` | The "kept" mark on `cairn backups`' bucket-down path was right but untested. Mutant M11 survived. |

**Requirements.** R1–R6 met.

**Observations.**
1. **The name's stamp anchor isn't pinned.** No test pins that the name must start with its stamp
   (M5 drops `^`; M9 changes `.match` to `.search`). Each mutant alone is equivalent, since
   `.match` anchors and `^` anchors. Only the pair would keep a hand-made `x<stamp>-pre-vN.db`.
2. **A renamed kept backup loses its protection.** That matches AGENTS § 5 ("its name is what
   marks it"), but the deploy guide didn't say so.
3. **`keep=0` deletes the backup just written.** This is older behaviour that this change leaves
   alone. Pre-migration backups survive it.
4. **Restoring an older-schema backup writes a new kept `-pre-vN`.** That falls under the Q1
   ruling (kept until deleted by hand).

**Scope.** None.

## Foreman ruling (2026-12-03)

The foreman fixed F1 and observations 1 and 2 in 8da8ffe:
- **F1:** the bucket-down test now lists a kept backup and asserts its mark. M11 is killed
  (`AssertionError: assert False`).
- **Observation 1:** a parametrize row, `x20261203T072733Z-pre-v9.db`, pins the anchor for the
  pair. M5 and M9 each stay equivalent alone, as above.
- **Observation 2:** `docs/deploy.md` now says that renaming a kept backup drops its protection.

Observations 3 and 4 are accepted as they are.

**Verdict: approved.**
