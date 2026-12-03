---
slug: object-storage
title: Copy backups off the server to an S3-compatible bucket, and restore from one
kind: feature
appetite: big
status: in_review
branch: feature/object-storage
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: The bucket client, its settings, and the fake that tests it
  status: done
  satisfies:
  - R2
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  attempts: 1
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -q tests/test_bucket_vectors.py && uv run pytest -q tests/test_bucket.py -k "test_client_ or test_settings_" && uv run pytest -q && sh spec/object-storage/verify/gate.sh hygiene
- id: P2
  name: Copy each good backup and the files it names to the bucket
  status: done
  satisfies:
  - R1
  - R3
  - R4
  - R6
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: downhill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -q tests/test_bucket.py -k "test_copy_ or test_no_bucket_" && uv run pytest -q && sh spec/object-storage/verify/gate.sh hygiene
- id: P3
  name: List the bucket's backups and restore from the bucket
  status: done
  satisfies:
  - R7
  - R8
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: downhill
  attempts: 1
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -q tests/test_bucket.py -k "test_listing_ or test_restore_" && uv run pytest -q && sh spec/object-storage/verify/gate.sh hygiene
- id: P4
  name: Admin → System's bucket line, the docs, and the container's CA check
  status: done
  satisfies:
  - R5
  - R9
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: downhill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -q tests/test_bucket.py -k "test_admin_ or test_secret_" && uv run pytest -q && sh spec/object-storage/verify/gate.sh hygiene && sh spec/object-storage/verify/gate.sh docs
review:
  last_reviewed_commit: a05f7cae4fc8dc548ac943c8526627ff9d86877d
  verdict: approved
  blocked_reason: ''
  cycle: 3
---

# TECH.md — Copy backups off the server to an S3-compatible bucket, and restore from one

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/object-storage/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs, and the whole
  design as a prototype, [`research/prototype.patch`](research/prototype.patch) (against
  `908bec9`). Build may start from it; it is evidence, not a spec: PLAN wins where they differ.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- **Stage before verify,** by path, as code-build Step 6 says: `gate.sh hygiene` reads the cycle's
  added and changed files from the index against `merge-base HEAD main` (`GATE_BASE` overrides).
- **The `-k` selections are the phase's own tests.** Each phase's tests in
  `tests/test_bucket.py` start with the prefix its `verify:` selects (P1 `test_client_`,
  `test_settings_`; P2 `test_copy_`, `test_no_bucket_`; P3 `test_listing_`, `test_restore_`; P4
  `test_admin_`, `test_secret_`), and no test of another phase contains those prefixes, so a
  phase whose tests are missing collects nothing and goes red (pytest exit 5).
- **No real bucket, no network.** Tests use `tests/s3fake.py` on 127.0.0.1 port 0; examples and
  docs use `https://bucket.example.org`. No spec ids in source or tests (`gate.sh hygiene`).

---

## Phase P1 — The bucket client, its settings, and the fake that tests it
**Satisfies:** R2 · **Depends on:** —
**Goal:** a `Bucket` built from settings can put, get and list against the fake, signed as AWS
signs; a half-set bucket stops every command.

- [x] `src/cairn/bucket.py` (new): `Bucket` (frozen; `secret` `field(repr=False)`), `put(key,
      path, sha256)`, `get(key, write) -> bool`, `keys(prefix) -> dict[str, int]`, module-level
      `sign(...)`, `BucketError`, `file_sha256`. PLAN § 2 "The client"; prototype for shape.
      Explicit `content-length` on PUT; `host` passed and signed; `{*}` wildcards in XML;
      errors carry status, `Code`, `Message` only.
- [x] `src/cairn/config.py`: the `bucket` group in `DEFAULTS` (whole group, region
      `us-east-1`); `Settings.bucket: Bucket | None`; `Settings.build(config, environ=None)`,
      with `load` alone passing `os.environ`; `bucket(group, environ)` taking each
      `CAIRN_BUCKET_*` from `environ` as written when present (cmdkit types env values), else
      `str(x or "")` from the group; refusing a partial set with a `ConfigError` naming each
      missing `CAIRN_BUCKET_*`, and a non-http(s) endpoint.
- [x] `src/cairn/cli/__init__.py`: `BucketError` prints `cairn: …`, exit 1. `BackupError`'s
      handling stays as it is (R1).
- [x] `tests/conftest.py`: an autouse fixture removes every `CAIRN_BUCKET_*` variable from the
      environment, so no test can reach a bucket the developer configured (§ Invariants 9).
- [x] `tests/s3fake.py` (new): PLAN § 6 "Client and fake" — 127.0.0.1:0; the path and query
      decoded, re-encoded and sorted by the fake itself before `cairn.bucket.sign` re-verifies
      the signature; region `auto`, key id `0012345`; body checked against its signed hash;
      400 without `list-type=2`; pages of three with tokens holding `+ / =`; every request
      logged, every completed PUT over a held key logged as an overwrite, `do_DELETE` answers
      405; `refuse`, `cut_after`, `fail` (key prefixes answered 500) faults. The `fake` fixture
      asserts no overwrite and no DELETE after every test.
- [x] `tests/test_bucket_vectors.py` (new): the four AWS S3 examples, verbatim, with the source
      URL ([research/02](research/02-sigv4-client.md)).
- [x] `tests/test_bucket.py` (new): `test_client_*` (put/get/list across pages, a missing key,
      a 403 and a wrong secret as `BucketError` without the secret, a cut-short PUT stores
      nothing, an HTML answer to a listing is a `BucketError`) and `test_settings_*` (none set
      → `None`; each partial set → `ConfigError` naming the missing names; through
      `Settings.load` with the env set, `CAIRN_BUCKET_KEY_ID=0012345`,
      `CAIRN_BUCKET_KEY_SECRET=12e4` and `CAIRN_BUCKET_REGION=auto` reach the `Bucket` as
      written; `cairn serve` and `cairn backups` exit 2 on a partial set).
- [x] Same commit: README's and `docs/deploy.md`'s settings tables gain the five
      `CAIRN_BUCKET_*` rows; `docs/architecture.md` maps `bucket.py`.
- **Verify:** the frontmatter's `verify:`: ruff, the vectors, the `client`/`settings` tests, the
  full suite, `gate.sh hygiene` (`ok no-new-dependency`, `ok no-spec-ids`).
- **Touches:** `src/cairn/bucket.py`, `src/cairn/config.py`, `src/cairn/cli/__init__.py`,
  `tests/s3fake.py`, `tests/test_bucket_vectors.py`, `tests/test_bucket.py`, `README.md`,
  `docs/deploy.md`, `docs/architecture.md`.

## Phase P2 — Copy each good backup and the files it names to the bucket
**Satisfies:** R1, R3, R4, R6 · **Depends on:** P1
**Goal:** a good run from the scheduler, `cairn backup` or *Back up now* ends by copying to the
bucket; a failed copy is logged and recorded and changes nothing local; no bucket, no connection.

- [x] `src/cairn/db/migrations/010_backup_copy.sql` (new): `copy_finished_at`, `copy_ok`,
      `copy_error` on `backup_run` (PLAN § 2 "Recording").
- [x] **Gate ruling first:** PLAN § 5, 5 (R4's reading). Build what the PLAN/TECH sign-off
      ruled, recorded in GOAL's Clarifications; (a) is what this checklist describes, (b) adds
      "and every earlier local backup whose run has `copy_ok = 0`" to `copy`'s caller.
- [x] `src/cairn/backup.py`: `run(..., bucket=None)`; after `prune`, on a good run only,
      `_copy_and_record` (an exclusive `fcntl.flock` on `backups/.copy.lock` around the copy);
      `copy(bucket, backup, store)` (list `files/`, put the missing, refuse a backup key already
      present, put the backup); `named(copy)`; `Scheduler(bucket=…)`. The `UPDATE` is its own
      short write after the network work.
- [x] Wiring: `web/__init__.py` (scheduler), `cli/data.py` (`cairn backup`),
      `web/routes/admin.py` (*Back up now*) pass `config.bucket`; `db/migrate.py` doesn't.
- [x] Same commit: § Invariants 5 in `AGENTS.md` says a good run's last step copies it to the
      bucket when one is set (files first, then the backup; never deletes or overwrites there).
- [x] `tests/test_bucket.py`: `test_copy_*` — files before the backup, each named blob once;
      a second run puts only the new blob and the new backup (from the request log; no
      overwrite and no DELETE is the fixture's own check); a refused, a cut-short and an unreachable bucket
      (a closed port) each leave `ok = 1`, the backup file and retention as before, with
      `copy_ok = 0` and a reason, and the next run copies what's missing; two runs started
      together on threads, sharing a blob the bucket lacks, put it once; a backup key already
      in the bucket is skipped and not re-sent; the pre-migration backup copies nothing.
      With `fake.fail` on one blob's prefix, the run is good, `copy_ok = 0`, and
      `backups/<name>` is not in the bucket (R3's order). `test_no_bucket_*` —
      `socket.socket.connect` patched to raise while `backup.run`, `cairn backup` and *Back up
      now* run with no bucket set.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/db/migrations/010_backup_copy.sql`, `src/cairn/backup.py`,
  `src/cairn/web/__init__.py`, `src/cairn/cli/data.py`, `src/cairn/web/routes/admin.py`,
  `AGENTS.md`, `tests/test_bucket.py`.

## Phase P3 — List the bucket's backups and restore from the bucket
**Satisfies:** R7, R8 · **Depends on:** P2
**Goal:** `cairn backups` says where each backup is; `cairn restore --bucket <name>` brings a
site back whole onto an empty data directory.

- [x] `src/cairn/backup.py`: `fetch(bucket, name, directory, store) -> (path, problems)` and
      `_fetch_file` (PLAN § 2 "Restore"): a plain `.db` name only (else `BucketError`); the backup via
      `<name>.partial` + `check` + rename, only if absent; each missing blob through
      `store.incoming(cap=<row's bytes>)`, kept only when its hash is its name.
- [x] `src/cairn/cli/data.py`: `cairn restore [--bucket] <file>` (help text says what it
      fetches); `cairn backups` merged listing with `disk` / `bucket` / `disk + bucket`, sorted
      by stamp then name, and today's exact lines with no bucket.
- [x] Same commit: § Invariants 5 says restore can fetch from the bucket first, then restores as
      from the disk.
- [x] `tests/test_bucket.py`: `test_listing_*` (no bucket: output identical to before; with one:
      a disk-only, a bucket-only and a both backup, newest first); `test_restore_*` — the drill:
      a site with attachments copies, then a fresh empty data directory with the same settings
      runs `cairn restore --bucket <name>`, and `create_app` on it serves every attachment's
      bytes (200, same content); a blob deleted from the fake and one with changed bytes are
      named `missing …` / `corrupted …` and never kept under the hash; a name with `/` or `..`
      is refused; `--bucket` with no bucket set says so; a name not in the bucket says so.
- **Verify:** the frontmatter's `verify:`.
- **Touches:** `src/cairn/backup.py`, `src/cairn/cli/data.py`, `AGENTS.md`, `tests/test_bucket.py`.

## Phase P4 — Admin → System's bucket line, the docs, and the container's CA check
**Satisfies:** R5, R9 · **Depends on:** P3
**Goal:** an admin sees whether a bucket is set and how the last copy went; an operator can set
one up, lock it down, limit it and drill a restore from the docs alone.

- [x] `web/routes/admin.py` `_system_context` adds `bucket` and `last_copy` (the newest good
      run's copy columns, so an unfinished copy reads "isn't in it yet");
      `templates/admin/backups.html` shows the line (PLAN § 2 "Admin → System").
- [x] `tests/test_bucket.py`: `test_admin_*` — `/admin/system` says "No bucket" with none; with
      one, the name, the endpoint and the last copy's result, before and after *Back up now*
      (the fragment); a good run whose copy hasn't finished (`copy_ok` NULL) reads "isn't in it
      yet". `test_secret_*` — after a refused and a cut-short copy, the secret is in
      none of: the page, the fragment, `caplog`, `backup_run.copy_error`, any raised message,
      `repr(settings)`.
- [x] `docs/deploy.md` (R9): the bucket's settings and layout (`files/<aa>/<sha256>`,
      `backups/<name>.db`); that a copy holds the whole database, password hashes included, and
      how to lock it down (a private bucket, credentials limited to it); an example lifecycle
      rule (`Expiration`, `"Prefix": "backups/"`) on the `backups/` prefix only; an example
      policy granting `s3:ListBucket`, `s3:PutObject` and `s3:GetObject` on the one bucket; the restore-from-bucket drill
      (`cairn restore --bucket`) for the container and the systemd paths; one line on
      `SSL_CERT_FILE` for hosts whose Python doesn't find the system CA bundle. Remove "Copy one
      off the server now and then" and "The backups to copy off the server are in" (R9 replaces
      them); the local drill stays as written. `README.md` says what the bucket is for in a line
      beside its settings rows.
- [x] `.github/workflows/ci.yml` *Container image*: one step that fails unless the image's
      Python loads CAs: `docker run --rm --entrypoint python cairn:ci -c "import ssl, sys;
      sys.exit(ssl.create_default_context().cert_store_stats()['x509_ca'] == 0)"`.
- [x] **Deferral ledger:** walk P1–P4's bodies and commit bodies (after the plan's last commit)
      for "do not fix here", "known limitation", "left as a follow-up", "deferred"; each has an
      `issues/{slug}.md` from the `ISSUE.md` template and a `ROADMAP.md` entry. Headings are not
      entries.
- [ ] **For a human (no gate sees these):** the Admin → System line's wording and look at a phone
      and a desktop width; the deploy guide's bucket drill read once as an operator would; the
      first copy against a real S3-compatible service (the team site after 2026-12-04).
- **Verify:** the frontmatter's `verify:` (adds `gate.sh docs`: `ok docs-sections`,
  `ok hand-copy-advice-gone`). Its literal checks: the five `CAIRN_BUCKET_*` names in README and
  `docs/deploy.md`; `bucket.py` in `docs/architecture.md`; in `docs/deploy.md`
  `files/<aa>/<sha256>`, `backups/<name>.db`, `password hashes`, `cairn restore --bucket`,
  `Expiration`, a `Prefix` on `backups/` and none on anything else, `s3:ListBucket`,
  `s3:PutObject`, `s3:GetObject`. Banned anywhere in `docs/deploy.md`: `s3:DeleteObject` and
  `s3:*` (say "no delete" in words), and the two hand-copy sentences. R9 is a committed document: the blind reviewer can read the docs,
  but the orchestrator grades R9's completeness against `gate.sh docs` and this checklist.
- **Touches:** `src/cairn/web/routes/admin.py`, `src/cairn/web/templates/admin/backups.html`,
  `tests/test_bucket.py`, `README.md`, `docs/deploy.md`, `.github/workflows/ci.yml`, and any
  `issues/` + `ROADMAP.md` pair the ledger needs.

---

## Amendment: review cycle 1 remediation (R1, 2026-12-02)

Review cycle 1 asked for changes (`REVIEW.md`); the foreman ruled them (GOAL Q (review)). P2, P3
and P4 were reopened and built together in one commit, since their findings share
`tests/test_bucket.py` and `backup.py`:

- P2 (F1, F2, F5): the catch-up of older backups goes. `copy(bucket, backup, store)` sends the
  run's own backup only, after the files it names that the bucket lacks; a backup already in the
  bucket is skipped, not refused. P2's checklist line "a backup key already in the bucket is
  refused and not re-sent" now reads "skipped and not re-sent". New tests: a failed copy
  superseded by the next good run, a file swept after a failed copy, two runs at once both
  recording `copy_ok = 1`, the copy running after retention.
- P4 (F3): the last copy is the newest run with `copy_finished_at` set, so a backup that copies
  nothing (a migration's) doesn't hide it; the line reads "no copy has finished yet" before the
  first. `bucket.py` joins § Invariants' high-blast-radius list.
- P3 (F4): `cairn backups` prints the disk's backups, then the bucket's error, and exits 1.

The gate for the combined tree is the profile's whole `verify` plus `gate.sh hygiene` and
`gate.sh docs`, run once; it stands in for P2's, P3's and P4's `verify:`, whose `-k` selections
the whole suite includes.

## Amendment: review cycle 2 remediation (R2, 2026-12-02)

Review cycle 2 asked for changes (`REVIEW.md`, cycle 2); the foreman ruled them. P1 to P4 were
reopened and built together in one commit, since every finding's test lands in
`tests/test_bucket.py`:

- P2 (F8, F6): with a bucket set, a whole run (backup, retention, copy) holds the exclusive lock
  on `backups/.copy.lock`, so runs on a host take turns; the copy itself takes no lock of its
  own. With no bucket, no lock is taken and no file is made. § Invariants 5 says so. New tests:
  two runs at once keeping one both record `copy_ok = 1`; Back up now waits for the scheduler's
  run; the two-runs tests share an `at_once` helper whose wait is bounded, so runs that take
  turns pass and runs that overlap are caught.
- P2 (F9): a file gone from the disk mid-run is a failed copy, not a raise (M19); a copy sends
  only the files its own backup names (M27).
- P3 (F9): restore fetches only the files `files/` lacks (M23).
- P1 (F9): an empty `CAIRN_BUCKET_REGION` is the default (M21), which now lives only in
  `DEFAULTS`.
- P4 (F7): `docs/deploy.md` no longer names providers' encryption defaults.

The gate for the combined tree is the profile's whole `verify` plus `gate.sh hygiene` and
`gate.sh docs`, run once; it stands in for each phase's `verify:`.

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[feature]` commit; stop and report.
