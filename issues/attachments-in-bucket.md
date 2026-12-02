---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Keep attachments' bytes in the bucket, not on the disk

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Attachments' bytes live in `files/` on the server's disk (`src/cairn/files.py`), written once
and named by their hashes. They grow the disk without bound: every file a team uploads stays
until no attachment names it, and then 30 days more. Once `object-storage` lands, a site with a
bucket keeps a second copy of each one there, but the disk still has to hold them all.

## Why it was deferred

The `object-storage` seed was widened on 2026-12-02 to put attachments in the bucket. At its gate
(2026-12-02) the maintainer narrowed that cycle to copying backups, and the files they name, to
the bucket, with attachments still stored and served from the disk
(`spec/object-storage/GOAL.md`, Q1). Moving attachments touches the upload, download and sweep
paths, all high blast (§ Invariants 6), and needs a move for the files already on a disk; it
would not have fit before the first team's site. Not a defect: the disk-only store is the design
of 0.1.0.

## Outcome / vision

With a bucket set, attachments live in it. New uploads go there and downloads are served from
there; the disk holds only uploads in progress. The bucket `object-storage` sets up is the same
bucket, with the same layout (`files/<aa>/<sha256>`), so a backup's copy and the live store are
one set of files. Without a bucket, nothing changes.

## Sketch of the acceptance criteria

- **R1** — WHILE no bucket is set, Cairn SHALL store and serve attachments on the disk exactly
  as before.
- **R2** — WHILE a bucket is set, an attachment's bytes SHALL be written to and read from the
  bucket, under the same content-hash names, and served with the same types, dispositions and
  rights checks as today.
- **R3** — IF an upload can't reach the bucket, THEN it SHALL fail plainly and leave nothing
  half-stored.
- **R4** — WHEN an operator turns the bucket on for a site that already has attachments, the
  files on the disk SHALL reach the bucket (a command or the upkeep moves them), and restore and
  a move between servers SHALL still work.

## Notes

- **`files.Store` is the seam.** It hides paths behind `has`, `keep`, `read_head`, `stored` and
  `remove`; a second store over the bucket fits there. Downloads are served today from a path on
  the disk, so serving from the bucket changes the download routes too.
- **Streamed or redirected downloads.** Downloads may stream through Cairn or redirect to a
  short-lived presigned URL. A shaping question, because the rights check stays Cairn's.
- **The sweep.** `object-storage` never deletes from the bucket, so every backup copy restores
  whole. If the live store moves to the bucket, the 30-day sweep would remove blobs there; shaping
  decides whether it does, and what an old backup copy then restores.
- **The client.** Reuse the S3 client `object-storage` builds; no second one.
- Related: `spec/object-storage/GOAL.md`, `issues/object-storage.md`.
- Found by: the `object-storage` gate, 2026-12-02 (split from the seed's widened scope).
