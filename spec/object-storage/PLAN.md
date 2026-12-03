# PLAN — Copy backups off the server to an S3-compatible bucket, and restore from one

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

One new module, `src/cairn/bucket.py`, is the only code that talks to the bucket: a frozen
`Bucket` value with three calls (`put` a file, `get` into a writer, `keys` under a prefix), signed
with AWS Signature Version 4 over `http.client`. `Settings.bucket` is that value or `None`, so with
no bucket set no code path can reach the network. `backup.run` gains one last step on a good run,
`copy`, and `cairn restore --bucket` gains one first step, `fetch`, which brings onto the disk what
it lacks and then restores exactly as from a local backup. The result of each copy is three
columns on `backup_run`. A prototype of the whole design is about 370 production lines, passes AWS's
published signature examples, and passes the full suite.

## 2. Design

**The client** (`src/cairn/bucket.py`, new, 150 lines with docstrings in the prototype). `Bucket(endpoint, name,
region, key_id, secret)`, a frozen dataclass with `secret` kept out of its `repr`.

- `put(key, path, sha256)`: streams the file with an explicit `Content-Length`, 1 MiB blocks, and
  the body's SHA-256 as `x-amz-content-sha256`, so the bucket refuses a body that arrives cut
  short or changed.
- `get(key, write) -> bool`: streams the object into `write` a chunk at a time; `False` on 404.
- `keys(prefix) -> dict[str, int]`: ListObjectsV2 (`list-type=2`), following continuation
  tokens; key → size. A body that isn't XML raises `BucketError`, not a traceback.
- `sign(...)`: the `Authorization` header, a module function so the AWS examples test it
  directly. It signs `host`, `x-amz-content-sha256` and `x-amz-date` on every request.
- One private `_call` builds the canonical query once (each name and value encoded with
  `quote(…, safe="")`, sorted) and sends exactly what it signed. It does the connection (`HTTPSConnection` for `https://`, `HTTPConnection`
  for `http://`), the signing, and the error mapping: anything other than 2xx (and 404 on a GET of
  a key) raises `BucketError("<METHOD> <key>: <status> <reason> <Code>: <Message>")`, and network
  errors raise it too. The S3 error body's other fields are never read, and the secret only seeds
  the HMAC key.
- Path-style keys (`<endpoint>/<bucket>/<key>`), a 60 s socket timeout, no retries: the next
  good run is the retry (R4). No delete call exists.

**Settings** (`src/cairn/config.py`). `DEFAULTS["bucket"] = {name, endpoint, region: "us-east-1",
key: {id, secret}}`, so `CAIRN_BUCKET_NAME`, `CAIRN_BUCKET_ENDPOINT`, `CAIRN_BUCKET_REGION`,
`CAIRN_BUCKET_KEY_ID`, `CAIRN_BUCKET_KEY_SECRET`, or `[bucket]` / `[bucket.key]` in TOML.
`Settings.build(config, environ=None)` calls `bucket(config.bucket, environ or {})`: `None` when
none of name, endpoint, key id and secret is set; `ConfigError` naming the missing ones when some
are; else a `Bucket`. cmdkit types environment values (`0012345` becomes `12345`, `12e4` a
float), so each `CAIRN_BUCKET_*` value is taken from `environ` as written when it is there, and
from the TOML group otherwise. Only `Settings.load` passes `os.environ`, so settings built in
tests never see the caller's environment. The endpoint
must start `http://` or `https://`. Every command loads settings, so a half-set bucket stops
`cairn serve` and every other command with exit 2, as a missing `CAIRN_SECRET` does (R2).

**The copy** (`src/cairn/backup.py`). `run(..., bucket=None)`; after `prune`, only when the run is
good, `_copy_and_record` calls `copy(bucket, dest, store)` and records the outcome:

```text
copy: held = bucket.keys("files/")
      for each blob the backup names: put files/<aa>/<sha256> unless held   (from Store.path)
      refuse if bucket.keys("backups/<name>") is non-empty                  (never written over)
      put backups/<name>                                                    (hashed in one pass)
```

`_copy_and_record` holds an exclusive `fcntl.flock` on `backups/.copy.lock` around `copy`, so
the scheduler, *Back up now* and a `cairn backup` in another process copy one at a time, and a
blob two runs both found missing is put once: the second lists after the first has finished.
Any exception from `copy` is caught there, logged (`backup <name>: copy to bucket <bucket>
failed: <reason>`) and written as `copy_ok = 0, copy_error = <reason>`; success writes
`copy_ok = 1`. The write is its own short `db.write()` after the network work, never around it.
`ok`, retention and the return value don't change, so `due_in`, `tick`, *Back up now* and
`cairn backup` behave as before. The scheduler (`Scheduler(bucket=…)` from `create_app`),
`cairn backup` and *Back up now* pass `config.bucket`; `migrate`'s pre-migration backup passes
nothing.

**Recording** (`src/cairn/db/migrations/010_backup_copy.sql`, new): `backup_run` gains
`copy_finished_at TEXT`, `copy_ok INTEGER CHECK (copy_ok IN (0, 1))`, `copy_error TEXT NOT NULL
DEFAULT ''`, the same shape as its `finished_at`, `ok`, `error`. `copy_ok IS NULL` is a run that
copied nothing. Additive only.

**Restore** (`backup.fetch(bucket, name, directory, store) -> (path, problems)`). `name` must be a
plain file name ending `.db`. If `backups/<name>` isn't on the disk, it is downloaded to
`<name>.partial`, checked with `quick_check`, and renamed; then every blob it names that `store`
lacks is fetched through `store.incoming(cap=<the blob row's size>)`, kept only when its hash is
its name, else dropped. The problems are `missing <sha12>` and `corrupted <sha12>` lines.
Its own refusals (a name that isn't a plain `.db` file name, a name not in the bucket,
`--bucket` with no bucket set) are `BucketError`s. `cairn restore --bucket <name>` prints the
problems as a warning, then runs today's restore on the local
copy unchanged (set aside, copy, migrate, counts, the files check). One rule: fetch what the disk
lacks, then restore as from the disk.

**Listing** (`cairn backups`). With no bucket, exactly today's lines. With one, the local and
bucket names merged, newest first (by stamp, then name), each line ending `disk`, `bucket` or `disk + bucket`.

**Admin → System** (`web/routes/admin.py`, `templates/admin/backups.html`). `_system_context`
adds `bucket` and `last_copy`, the newest *good* run's copy columns. The fragment shows "No
bucket: backups stay on this disk." or "Copied to bucket <name> at <endpoint>;" then one of: "the
newest backup isn't in it yet" (`copy_ok` NULL: not copied yet, still copying, or stopped by a
restart mid-copy), "the last copy went through <when>", "the last copy failed <when>: <reason>". It's in the fragment *Back up now* swaps, so it refreshes.

**CLI errors** (`cli/__init__.py`). `BucketError` prints `cairn: <message>` and exits 1, as
`DoorError` does. `BackupError`'s handling is left as it is (R1: no change without a bucket).

**Docs and invariants.** `README.md` and `docs/deploy.md` settings tables gain the five
`CAIRN_BUCKET_*` rows (same commit as the settings). `docs/architecture.md` maps `bucket.py`
(same commit as the module). § Invariants 5 gains the copy step and restore's second source (same
commit as the copy). R9's prose (layout, lock-down, lifecycle rule, drill) replaces the two "copy
it off by hand" passages, `docs/deploy.md:72-73` and `:165-167`, in the container and systemd
paths alike.

### Design fit

- **Seam:** `backup.run`'s end and `cairn restore`'s start; settings' existing layered groups.
- **Adds:** one concept, *the bucket*: a settings value that is either absent or a client with
  three calls. The copy and the fetch both follow "send/bring what the other side lacks"; copies
  take turns through one lock file.
- **Cost:** about 370 production lines added, 13 removed, measured on the prototype after the
  review: `bucket.py` 150 (131 non-blank, docstrings included), `backup.py` +112, `cli/data.py`
  +43/−8, `config.py` +40, migration 8, web and CLI wiring 17. Docs and tests apart.
- **Case analyses:** one grown, deliberately: `cairn backups` prints the old lines with no bucket
  and a `where` column with one (R1 holds the no-bucket output byte for byte). The alternative,
  always printing `disk`, changes output R1 freezes.
- **Deleted:** the docs' advice to copy a backup off by hand (`docs/deploy.md`, two passages).
  No code becomes redundant.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | `Settings.bucket is None` ⇒ `run`, `fetch`, `cairn backups` never build a connection; the existing suite unchanged; a test with `socket.connect` refused runs backup, list, restore and *Back up now* |
| R2   | `config.bucket()`: `ConfigError` naming each missing `CAIRN_BUCKET_*`; every command loads settings |
| R3   | `copy`: list `files/`, put the missing blobs, then put the backup; called last in a good `run` from the scheduler, `cairn backup` and *Back up now* |
| R4   | `_copy_and_record` catches everything, logs and records `copy_ok = 0` + reason; `ok`, `prune` untouched; the next run's listing finds what's still missing |
| R5   | `admin/backups.html` bucket line from `_system_context` (the newest good run's copy); `secret` `repr=False`, never in a message (errors carry status, Code, Message only) |
| R6   | no delete call; puts only keys absent from the listing; a backup key already present is refused; `prune` and `upkeep` act on the disk only |
| R7   | `cairn backups` merges `backup.listing` with `bucket.keys("backups/")`, `disk` / `bucket` / `disk + bucket` |
| R8   | `fetch` then today's restore; `--bucket`; `missing`/`corrupted` lines; drill test: empty data dir → restore → `create_app` serves every attachment |
| R9   | README + `docs/deploy.md`: settings, layout, lock-down (private bucket, credentials for it alone, the copy holds password hashes), a lifecycle rule on `backups/` only, the restore-from-bucket drill; the hand-copy advice removed |

## 3. Invariant gate (AGENTS.md constitution check)

Checked before research (from the GOAL) and again against this design.

- **§3 One writer** — the copy's network work runs outside any `db.write()`; the only writes are
  the existing `_record_*` and one short `UPDATE` after the copy.
- **§3 Migrations are additive** — `010_backup_copy.sql` adds three columns, rewrites nothing;
  the pre-migration backup runs on the old schema and never touches the new columns.
- **§3 Schema conventions** — `copy_finished_at` is UTC text from `cairn.db.now()`; `copy_ok`
  mirrors `ok`'s CHECK.
- **§5 Backups** — a backup is still `VACUUM INTO` + `quick_check` + rename; a failed copy keeps
  every good backup and changes nothing local. Restore still checks before use and sets the
  current database aside. This *is* a design change to §5: its text gains the copy step and the
  bucket as restore's second source, in the phase that builds each.
- **§5 30-day sweep** — unchanged, disk only; the bucket is never swept (R6), so any backup there
  restores whole.
- **§6 Attachments** — blobs are read through `Store.path` and written by `Store.incoming/keep`,
  unchanged; nothing on disk is named from user input (`name` must be a plain `.db` file name;
  blob paths come from 64-hex hashes `Store.path` validates); a fetched blob is kept only under
  the hash it has. Upload and download paths are untouched.
- **§6 Cairn never fetches a link** — the bucket is operator configuration, not a link from
  user content; nothing user-supplied becomes a URL.
- **§4 Secrets** — the bucket secret is configuration like `CAIRN_SECRET`, never stored in the
  database, never in a page, log or error (R5).
- **§9 Tests** — the fake binds 127.0.0.1 on port 0; names use `example.org` /
  `bucket.example.org`; tests never touch a real data directory or bucket.
- **Conventions** — settings rows in README and `docs/deploy.md` with the settings; `bucket.py` in
  `docs/architecture.md` with the module; §5 with the copy; no dependency, so `pyproject.toml` and
  `uv.lock` unchanged; no spec ids in source.
- **One process** — the copy runs in the scheduler's thread or the request/command that ran the
  backup; the one thing shared across processes is the lock file that makes copies take turns,
  beside the backups it guards.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `cairn backups` output branches on whether a bucket is set | R1 freezes today's output with no bucket; R7 needs "where" with one | always printing a `where` column changes the no-bucket output R1 holds |
| HEAD dropped from the GOAL's "put, get, head, list" | listing answers every "is it there?" the design asks, in fewer requests | a fourth call is more code for nothing the design uses |

Each row read against R1, R3, R6 and R7 as worded: the first keeps R1 exact; the second meets R3
and R6 by listing. R6 under two copies at once (the scheduler and a `cairn backup` in another
process) is met by construction, not by a row: copies take a lock file in `backups/`, one at a
time on the host. `If-None-Match: *`, the bucket-side alternative, is refused by some providers
(a per-provider case the GOAL rules out).

## 4. Rabbit holes (resolved)

- **Can a hand-written signer be trusted?** → Yes: a stdlib signer matches AWS's four published
  S3 examples verbatim and botocore on seven Cairn-shaped path-style requests
  ([02](research/02-sigv4-client.md)); the prototype's own `sign` passes the four examples.
- **Path-style vs virtual-hosted, provider quirks** → path-style, signed payload, no
  `If-None-Match`; no case per provider ([02](research/02-sigv4-client.md)).
- **Where the copy can fail without changing a run's meaning** → inside `run`, after `prune`,
  caught there ([01](research/01-contracts.md)).
- **cmdkit's env nesting and type coercion** → `CAIRN_BUCKET_KEY_ID` is `bucket.key.id`; read
  every value as `str(x or "")` ([01](research/01-contracts.md)).
- **moto vs a fake** → a fake in `tests/` ([03](research/03-test-stand-in.md)).
- **TLS in the container** → the image has `ca-certificates`; a CI line keeps it so
  ([03](research/03-test-stand-in.md)).
- **Prototype** → the design built whole, `research/prototype.patch` (against `908bec9`): ruff
  clean; 10 new tests plus the four AWS examples (client against the fake across pages, refusals, a cut upload, copy order
  and no rewrite, a refused blob keeps the backup out, a failed copy, no connection without a
  bucket, restore with a missing and a corrupted blob, a path as a name, a digits-only key id) pass, and the full suite passes (891 passed, 1
  skipped, 155 s on the planning host under other cycles' load). Its tests are evidence, not build's
  names: TECH names the tests each phase writes.
- **Adversarial review** (trigger 3: the fake is test infrastructure) → ran once; § 4.1.

### 4.1 Adversarial review

One fresh reviewer on GOAL, the draft PLAN and TECH, `verify/gate.sh` and the prototype; eleven
findings, all folded:

1. *The fake signed with Cairn's own `sign` over the query as sent*, so an encoding or ordering
   error made the same way on both sides passed (`prefix=files/` unencoded; an unsorted
   `continuation-token` breaking page 2 past 1000 blobs). → The fake now decodes the path and
   query and re-encodes and sorts them itself, and its tokens carry `+ / =`. Both mutants were
   planted in the prototype and both now fail with `SignatureDoesNotMatch`.
2. *R3's order was untested when one blob fails* (every fault also broke the backup's own PUT).
   → The fake's `fail` prefixes refuse chosen keys; a test asserts the backup stays out.
3. *`-k` substring selections could pass on another phase's tests.* → Selections name whole
   prefixes (`test_client_`, …).
4. *"No key put twice" would fail a good retry after a cut upload.* → The fake records true
   overwrites (a completed PUT over a held key) and the fixture asserts none, and no DELETE,
   after every test.
5. *The region was never exercised.* → The fake's region is `auto`; a settings test carries it.
6. *The fake answered any GET as ListObjectsV2.* → 400 without `list-type=2`.
7. *R4's reading.* → Kept as the product-owner question (§ 5, 5), to be ruled at this gate.
8. *A copy cut by a restart left the admin line showing the previous copy.* → The line reads
   the newest good run, so an unfinished copy shows as "isn't in it yet".
9. *The docs gate passed a lifecycle rule on `files/` and a policy without `s3:ListBucket`.* →
   `gate.sh docs` requires a `Prefix` on `backups/` only, `s3:ListBucket`, `s3:PutObject`,
   `s3:GetObject`, and bans `s3:DeleteObject` and `s3:*`; green and both mutants dry-run.
10. *Mapping `BackupError` in the CLI changed no-bucket behaviour* (R1). → Only `BucketError` is
    mapped; fetch's refusals are `BucketError`s.
11. *cmdkit types environment values*, so a digits-only key id lost its zeros. → Raw values from
    `environ` (§ 2, Settings); a test uses `0012345` and a secret `12e4`.

Also folded: the merged listing sorts by stamp then name; a non-XML listing is a `BucketError`.

## 5. Risks & open questions

1. **Two hosts copying to one bucket** would race past the lock file; one bucket per site is a
   GOAL non-goal, so it is out of scope.
2. **A developer's own `CAIRN_BUCKET_*` variables.** Settings built in tests never read the
   environment, and `tests/conftest.py` removes `CAIRN_BUCKET_*` for tests that run the CLI
   (§ 9: tests never touch a real bucket).
3. **An early 403 during a large PUT** surfaces as a connection error rather than the S3 code; it
   is still a failed, recorded copy. Accepted.
4. **Back up now with a large first copy** runs the upload inside the request, as it already runs
   the backup; a proxy may time the page out while the copy finishes server-side and records its
   result. Accepted for a small team's site; the scheduler does the regular copies.
5. **Product-owner question — R4's "the next good backup SHALL copy whatever the bucket still
   lacks".** This design copies, on each good run, that run's backup and every file it names that
   the bucket lacks. A backup whose own copy failed is not sent later: the next backup, newer and
   naming every file still in use, supersedes it. Reading (b) would also send every earlier local
   backup whose copy failed (by `backup_run.copy_ok = 0`), about 10 more lines and one more rule.
   **Recommendation: (a), as designed.** The bucket's job is the newest whole copy; (b) adds a
   catch-up path that the lifecycle rule would expire anyway. The adversarial review read GOAL's
   words as leaning to (b); P2 builds whichever the gate rules, and the ruling goes into GOAL's
   Clarifications before P2.
6. **RHEL-family hosts with a uv-managed Python** may not find the system CA bundle; unverified.
   `docs/deploy.md` names `SSL_CERT_FILE` as the fix in one line.

## 6. Verification strategy

- **Signer:** `tests/test_bucket_vectors.py`, the four AWS S3 examples as constants with their
  source URL.
- **Client and fake:** `tests/s3fake.py`, a `ThreadingHTTPServer` on 127.0.0.1:0 that
  canonicalizes each request itself (decode, re-encode, sort) and verifies its signature with
  `cairn.bucket.sign` under region `auto` and key id `0012345`; checks the body against its signed
  hash; answers 400 to a listing without `list-type=2`; pages three keys at a time with tokens
  holding `+ / =`; records every request (DELETE answered 405) and every true overwrite; and has
  `refuse` (403), `cut_after` and per-prefix `fail` (500) faults. The fixture asserts no overwrite
  and no DELETE after every test.
- **Behaviour:** `tests/test_bucket.py` drives `backup.run`, `backup.fetch`, the CLI's
  `backups`/`restore` (in-process via `cairn.cli.main` with settings pointing at the fake), and
  `/admin/system` through the test client. R6 is asserted from the fake's logs after every test (no
  overwrite, no DELETE). R5 greps `caplog`, the page and `copy_error` for the secret after a refused and a cut
  copy, and with a refused blob the backup stays out of the bucket (R3). R8's drill: an empty data directory, `cairn restore --bucket <name>`, then `create_app`
  serves every attachment the backup names.
- **R1:** the existing suite unchanged, plus one test with `socket.socket.connect` patched to
  raise while backup, listing, restore and *Back up now* run with no bucket.
- **Each phase:** ruff, then the phase's test files, then the full suite (`uv run pytest`, ~30 s).
  The browser smoke is CI's (*Browser smoke (§5)*); nothing it drives changes except the admin
  fragment's one line.
- **What no gate sees** (a human checks, P4's body): the Admin → System line's wording and look
  on a phone and a desktop width; the docs' drill read through once as an operator would; a copy
  against a real S3-compatible service, which no test reaches (first real use is the team site
  after 2026-12-04).

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
