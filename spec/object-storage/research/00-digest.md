# Research digest — object-storage

Three briefs, fanned out because the change touches high-blast paths (`backup.py`, `files.py`
through `Store`, a migration) and `appetite: big`. Each decision below is the one the plan takes;
where briefs differ, the resolution is stated.

## Decisions

1. **Three calls, not four.** The client needs put, get and list (ListObjectsV2). HEAD is dropped:
   one listing per copy finds what's missing, and a 404 on restore is "missing from the bucket"
   ([02](02-sigv4-client.md) (c)). The GOAL's "put, get, head, list" was the shaping estimate, not
   an R-ID.
2. **Path-style addressing, signed payloads, no `If-None-Match`.** `<endpoint>/<bucket>/<key>`
   works on every listed provider with only an endpoint; the body's SHA-256 is signed, so the
   bucket itself refuses a corrupted or short upload; `If-None-Match: *` is a per-provider case
   (Backblaze B2 rejects it) and is not sent ([02](02-sigv4-client.md) (a), (b), (d)).
3. **No dependency.** A stdlib signer reproduces AWS's four published S3 examples and agrees with
   botocore on every request shape Cairn sends; the prototype's whole client is 147 lines (128
   non-blank) with docstrings. `minio` is not needed ([02](02-sigv4-client.md)).
4. **Never overwrite by listing.** Blobs absent from the `files/` listing are put; a backup's name
   already in the bucket is refused as a copy failure, never re-sent (after a restore onto a new
   disk, local naming can't see the bucket's names) ([02](02-sigv4-client.md) (d)).
5. **The copy sits inside `run`, after `prune`, only on a good run, and never raises.** `tick`,
   *Back up now* and `cairn backup` catch only `BackupError`, and `due_in` reads `ok = 1`, so a
   failed copy is caught in `run`, recorded in its own columns and leaves `ok` alone
   ([01](01-contracts.md) 1).
6. **The pre-migration backup never copies.** It runs on the old schema with `check_blobs=False`
   (`migrate.py`); only the scheduler, `cairn backup` and *Back up now* pass a bucket
   ([01](01-contracts.md) 2).
7. **Settings.** cmdkit splits env names on every underscore, so the keys are `bucket.name`,
   `bucket.endpoint`, `bucket.region` and `bucket.key.id` / `bucket.key.secret`
   (`CAIRN_BUCKET_KEY_ID`, `CAIRN_BUCKET_KEY_SECRET`). `DEFAULTS` holds the whole group, values
   are read as `str(x or "")` (cmdkit turns `''` into None and digits into int), and the secret is
   `field(repr=False)` because `Settings`' repr is printed nowhere today but could be
   ([01](01-contracts.md) 3, 5).
8. **Recording.** Migration `010` adds `copy_finished_at`, `copy_ok`, `copy_error` to
   `backup_run`, shaped like its `finished_at`, `ok`, `error`; `ADD COLUMN` on a STRICT table has
   precedent (002, 005, 007). The bucket line lives in `admin/backups.html`, the fragment *Back up
   now* swaps ([01](01-contracts.md) 4, 6, 7).
9. **Restore reuses `Store` unchanged:** `incoming(cap)` with the blob row's own size as the cap,
   `finish`, then `keep` only when the hash equals the name, else `drop`
   ([01](01-contracts.md) 8).
10. **Test stand-in: a fake in `tests/`.** About 130 lines of standard library; every fault the
    criteria name is an attribute, and every request is logged so R6 is asserted from the log.
    moto would add 36 locked packages (the boto3 closure the GOAL rejected), doesn't check
    signatures by default, and has no fault injection ([03](03-test-stand-in.md)). The fake
    re-verifies each signature with Cairn's own signer, so it catches a request sent differently
    from what was signed; the signer itself is anchored by AWS's vectors.
11. **TLS.** `python:3.14-slim` installs `ca-certificates` and Python finds it; the `Dockerfile`
    needs no change. `deploy/cairn.service` leaves `/etc/ssl` readable and allows outbound
    traffic. A one-line CI check in *Container image* keeps it so ([03](03-test-stand-in.md) 2,
    3).

## Contradictions resolved

- 02 says "a backup name already present is refused"; 01 asks for copy failures to stay inside
  `run`. Both hold: the refusal is a copy failure, recorded and logged, the backup stays good.
- 01 flags the R6 race (the scheduler and a `cairn backup` in another process putting the same
  blob). Accepted as a risk: the bytes are identical (the key is their hash), and the fix
  (`If-None-Match`) is the per-provider case decision 2 rejects. See PLAN § 5.
