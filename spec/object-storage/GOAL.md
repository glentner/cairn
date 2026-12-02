# GOAL — Copy backups off the server to an S3-compatible bucket, and restore from one

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** object-storage
- **kind:** feature
- **appetite:** big

## Problem

Everything a Cairn site keeps is on one disk: the database, its backups in `backups/`
(`src/cairn/backup.py`), and attachments' bytes in `files/` (`src/cairn/files.py`). A backup is
the database copy plus that directory. Backups protect against bad writes and make moving
servers easy, but not against losing the disk or the server: when the disk goes, the backups go
with it. Local retention also deletes old backups for good. Today `docs/deploy.md` asks the
operator to copy a backup off the server "now and then", by hand.

The first real site for a team goes up after 2026-12-04, on a VM with systemd and a local disk.
That site needs a copy of its data somewhere else, made without anyone remembering to, and a
known way to bring the site back from it onto a new disk.

## Outcome / vision

Object storage is optional, and the only new idea an operator learns is "a bucket". With no
bucket set, Cairn behaves exactly as it does today. With one set:

- Backups run exactly as now: local, checked, pruned by local retention. One step is added at
  the end of a good run. The backup is copied to the bucket, together with every attachment
  file it names that the bucket doesn't already hold. A backup in the bucket is complete: it
  never names a file the bucket lacks. When a local backup rotates out, its copy remains.
- The bucket looks like the data directory: `backups/<name>.db` and `files/<aa>/<sha256>`. An
  operator who opens it in any S3 browser sees what they would see on the disk.
- Attachments are still stored and served from the disk, unchanged. The bucket holds copies.
- Losing the disk is a drill, not a disaster. On a new machine with the same settings,
  `cairn restore` fetches a backup and its files from the bucket and the site comes back whole.
- Admin → System says whether the bucket is set and how the last copy went.

The design stays one storage seam a reader can follow: one small module that talks to the
bucket, called from the end of a backup run and from restore. Nothing else in Cairn learns that
a bucket exists. The decision on design for human understanding (2026-12-02) governs: no new
concept beyond the bucket, no special cases per provider.

The workload is a small team's site: a database up to about 1 GB and attachments up to
`CAIRN_MAX_UPLOAD` each, copied over an ordinary network link. A copy streams from disk and
doesn't hold a whole file in memory.

## Acceptance criteria (the contract)

- **R1** — WHILE no bucket is set, Cairn SHALL take, check, prune, list and restore backups, and
  store, serve and sweep attachments, exactly as before, and SHALL make no connection to object
  storage.
- **R2** — IF the bucket's settings are only partly set, THEN `cairn serve` and every command
  that uses the bucket SHALL refuse to start, with a message naming the missing settings (as a
  missing `CAIRN_SECRET` does today).
- **R3** — WHEN a backup run (scheduled or `cairn backup`) produces a good backup while a bucket
  is set, Cairn SHALL, as the run's last step, copy to the bucket every attachment file that
  backup names which the bucket doesn't yet hold, and then the backup itself, under
  `files/<aa>/<sha256>` and `backups/<name>.db`. A backup SHALL appear in the bucket only after
  every file it names is there.
- **R4** — IF copying to the bucket fails (unreachable, credentials refused, an upload cut
  short), THEN the local backup SHALL stay and count as good, local retention SHALL run as
  before, the failure and its reason SHALL be logged and recorded with the run, and the next good
  backup SHALL copy whatever the bucket still lacks.
- **R5** — Admin → System SHALL show whether a bucket is set and, when it is, its endpoint, its
  name, and the last copy's time and result. The bucket's secret key SHALL NOT appear in any
  page, log line or error message.
- **R6** — Cairn SHALL NOT delete or overwrite any object in the bucket: local retention and the
  attachment sweep act on the disk only.
  [NEEDS CLARIFICATION: Q2, retention in the bucket; R6 holds as written under the
  recommended answer]
- **R7** — WHEN a bucket is set, `cairn backups` SHALL list the bucket's backups as well as the
  local ones, saying where each one is.
- **R8** — WHEN an operator runs `cairn restore` with its bucket option and a backup's name,
  Cairn SHALL download that backup and every file it names that `files/` lacks, check them as a
  local restore does, and restore as today: the app stopped, the current database set aside,
  never overwritten. A site restored this way onto an empty data directory, with only its
  settings, SHALL start and serve every attachment the backup names. IF a file the backup names
  is missing from the bucket or fails its hash, THEN the restore SHALL say which, as a local
  restore does today.
- **R9** — `README.md` and `docs/deploy.md` SHALL document the bucket's settings, its layout,
  an example lifecycle rule that expires only `backups/`, and a restore-from-bucket drill,
  replacing the advice to copy a backup off by hand.

## Non-goals (no-gos)

- **Attachments living in the bucket**: serving downloads from it, uploads going straight to
  it, presigned URLs, the disk holding only uploads in progress, moving existing attachments off
  the disk. The seed's widened outcome; a follow-up seed (Q1). Attachments' upload and download
  paths don't change in this cycle.
- **Cairn pruning the bucket**, and any sweep of `files/` in the bucket (Q2). An operator limits
  the bucket with the provider's lifecycle rule.
- **Encrypting copies inside Cairn** before they leave (Q3).
- **Copying local backups taken before the bucket was set.** The first good backup after it is
  set copies every file it names, which covers the attachments.
- **More than one site in a bucket**, or a key prefix inside one: one bucket per site.
- **Other storage**: native Google Cloud Storage or Azure Blob APIs, SFTP, rsync. Anything that
  speaks the S3 API with signature version 4 is in scope, so the endpoint is configurable.
- **Objects over 5 GB** (S3's single-request limit) and multipart uploads.
- **Setting up the bucket from the web interface**, a "test the bucket" button, or alerts by
  email. Settings come from configuration; the result shows in Admin → System and the log.
- **Restoring into a running app**, and any change to how local backups are taken, checked,
  named or pruned.

## Clarifications

Open, for the product owner. Each blocks the plan until answered; "as recommended" answers all
three.

- **Q1** [NEEDS CLARIFICATION: attachments in this cycle?]
  - **(a) Recommended:** each good backup copies the files it names to the bucket; attachments
    are still stored and served from the disk. Small, and the site survives losing its disk.
  - (b) Attachments live in the bucket, as the seed's widened outcome reads: uploads and
    downloads go through it. Touches the upload, download and sweep paths (high blast) and needs
    a move for existing files; it would not fit before the first site.
  - (c) The database only. Losing the disk then loses every attachment's bytes.
- **Q2** [NEEDS CLARIFICATION: how many backup copies stay in the bucket?]
  - **(a) Recommended:** every copy. Cairn never deletes from the bucket; `docs/deploy.md` shows
    a lifecycle rule that expires old `backups/` objects for an operator who wants a limit. At
    the default 6-hour interval that is four copies a day.
  - (b) Cairn keeps the newest N copies in the bucket (one new setting) and never removes files.
  - (c) The bucket keeps the same number as the disk (`backup.keep`). Then a rotated-out backup
    is gone from both places, which defeats half the point.
- **Q3** [NEEDS CLARIFICATION: is the bucket's own protection enough for the copies?]
  - **(a) Recommended:** yes. A private bucket, credentials scoped to it, and the provider's
    encryption at rest. Copies hold the whole database, password hashes included, so the docs
    say so plainly.
  - (b) Cairn encrypts each copy before it leaves, with a key the operator must keep somewhere
    other than the server. A second secret to lose, and a new concept to learn.

Shaping calls (2026-12-02), made without the owner and open to change at sign-off:

- **Settings.** One `bucket` group in the existing layered configuration (environment over TOML):
  endpoint URL, bucket name, region (with a default) and the access key's id and secret, as
  `CAIRN_BUCKET_*` variables (the plan names them). Setting the bucket's name turns the feature
  on; the rest are then required (R2). The examples use `https://bucket.example.org`.
- **Admin → System shows "no bucket"** when none is set. That one line is the only visible
  change for a site that doesn't set a bucket; R1 covers behaviour, not that line.
- **The order of a copy:** files first, then the backup, so a copy cut short leaves nothing in
  the bucket that names a missing file (R3). Blobs are named by their hashes and written once,
  and backup names are timestamps, so nothing is ever overwritten.
- **The sweep question in the seed** is settled by R6: the bucket is never swept, so any backup
  in it restores whole. Its cost is that deleted attachments' bytes stay in the bucket.
- **Restore is in this cycle** (R8). Without it the copy is a promise nobody has tested.
- **Dependency:** none at runtime, by preference. Cairn needs four bucket operations (put, get,
  head, list) signed with AWS signature version 4: HMAC-SHA256 over the standard library's HTTP
  client, on the order of a hundred production lines. Weighed against it:
  - `boto3`: rejected. Large, and it pulls in `botocore`, `s3transfer`, `jmespath`,
    `python-dateutil` and `urllib3` for four calls.
  - `minio`, the Python client: the fallback, pinned exactly per § Conventions, if the plan shows
    the standard-library client needs special cases per provider or grows well past that size.

  Tests use an in-process S3 stand-in (for example `moto` in server mode, as a dev-only
  dependency, or a small fake in `tests/`); there is no real bucket in CI. A hand-written signer
  is also checked against AWS's published signature test vectors.

## Notes for the plan

- **High-blast paths** (§ Invariants, human gate; a plan touching one runs research):
  `src/cairn/backup.py` (§5: the copy is a new last step of a run, and restore grows a source);
  `src/cairn/files.py` (§6: read blobs through `Store`, ideally without changing it);
  `src/cairn/db/migrations/` (§3: if recording the copy's result with the run needs columns on
  `backup_run`, the migration is additive). `src/cairn/config.py`, the CLI's `backup`, `backups`
  and `restore` (`src/cairn/cli/data.py`), and `admin/system.html` are touched too.
- **Same-commit rules:** a new module updates `docs/architecture.md`; the settings update the
  README's table and `docs/deploy.md`'s; the copy is a design change to § Invariants 5, which
  says so in the same commit; a dependency is pinned in `pyproject.toml` and locked in `uv.lock`.
- **The container's TLS:** the standard library verifies the endpoint's certificate with the
  system's CA bundle, so the image and the VM both need one. Confirm the container image has it.
- **Earlier contracts.** `spec/deploy-systemd/GOAL.md` left "backups and the restore drill"
  in `docs/deploy.md` unchanged; R9 changes them on purpose, adding the bucket and its drill.
  The local drill stays as written.
- **Size.** Nine criteria, one deliverable: at the edge of the size circuit-breaker.

## Related materials

- Seed: [`issues/object-storage.md`](../../issues/object-storage.md) (found by the spike's end
  report, 2026-11-30; widened 2026-12-02; narrowed here, see Q1)
- `src/cairn/backup.py`, `src/cairn/files.py`, `src/cairn/config.py`, `src/cairn/cli/data.py`,
  `src/cairn/db/migrations/001_initial.sql` (`backup_run`)
- `docs/deploy.md` (Backups, Drill), `deploy/cairn.service`
- § Invariants 3, 5 and 6 in `AGENTS.md`
