---
status: adopted:object-storage
kind: feature
appetite: big
lane: public
---

# Keep attachments and backup copies in S3-compatible object storage

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Everything Cairn keeps is on one volume:
- the database;
- its backups, in `backups/` (`src/cairn/backup.py`);
- attachments' bytes, in `files/` (`src/cairn/files.py`).

Backups protect against bad writes, and make moving servers easy. They don't protect against losing the disk or the server. Retention prunes old backups for good. Attachments grow the volume without bound. The deploy guide asks the operator to copy a backup off by hand now and then.

## Why it was deferred

Out of the spike (design §4). Seeded first as "Copy backups off the server" (2026-11-30). Widened by the maintainer on 2026-12-02: when a bucket exists, attachments live there too.

## Outcome / vision

S3-compatible object storage is optional. With no bucket configured, Cairn behaves exactly as it does today. With one configured:
- **Attachments live in the bucket.** New uploads go there, and downloads are served from there. The volume holds only uploads in progress.
- **Backups run exactly as now**, still local, still checked, still pruned by local retention. One step is added at the end: a good backup is copied to the bucket. So when a local backup rotates out, its copy remains.
- **Admin → System** shows the bucket, and the last copy's result.

## Sketch of the acceptance criteria

- **R1** — WHEN no object storage is configured, Cairn SHALL store attachments and backups on the volume exactly as before.
- **R2** — WHEN object storage is configured, an attachment's bytes SHALL be written to and read from the bucket, under the same content-hash names, and served with the same types, dispositions and rights as today.
- **R3** — WHEN a backup passes its check and object storage is configured, Cairn SHALL copy it to the bucket as the run's last step and record the result. Local retention SHALL NOT delete the bucket's copy.
- **R4** — WHEN a copy or an upload to the bucket fails, the local backup SHALL be kept, and the failure SHALL be plain in Admin → System. An attachment upload that can't reach the bucket SHALL fail plainly, never half-stored.
- **R5** — WHEN an operator turns object storage on for an existing instance, the attachments already on the volume SHALL reach the bucket. A command or the upkeep moves them, and restore and a move between servers still work.

## Notes

- **Sweep vs. old backups.** The upkeep removes an unnamed blob after 30 days. If every backup is kept in the bucket, an old backup can name a blob the sweep has removed, so restoring it would lose files. Shaping decides between:
  - never sweeping blobs from the bucket;
  - sweeping only what no kept backup names;
  - stating that a restore older than 30 days may miss files.
- **Retention in the bucket.** "Keep every backup" is the default reading. A bucket lifecycle rule is the operator's to set; say so in `docs/deploy.md`.
- **`files.Store` is the seam.** It already hides paths behind `has`, `keep`, `read_head`, `stored` and `remove`. A second store over S3 fits there. Downloads may stream through Cairn or redirect to a short-lived presigned URL; that's a shaping question, because rights checks stay Cairn's.
- **Configuration.** Use the usual S3 settings: endpoint, bucket, region, key and secret, through the existing config and secrets path. Name S3-compatible stores (MinIO, R2, Ceph) as in scope, so the endpoint is configurable.
- **Tests.** Need an in-process S3 stand-in (moto or a local MinIO). No real bucket in CI.
- **Restore.** `cairn restore` from a bucket copy is in scope or a follow-up; decide at shaping.
- **Found by:** the spike's end report (2026-11-30). Widened by the maintainer (2026-12-02).
