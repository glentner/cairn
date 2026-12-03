# Research 01 — contracts the object-storage plan must respect

Read-only survey of the code at the cycle's base. Paths are relative to the repo root.

## 1. `backup.py` and its callers

- `run(db, directory, *, keep, reason, files, check_blobs=True)` (`src/cairn/backup.py:49-103`):
  `_record_start` (INSERT `backup_run (file)`, :188-192) → `VACUUM INTO` partial → `check` →
  rename → `check_files` on the **copy** (:84, :131-141) → `_record_finish(ok=…)` (:90/:93) →
  `PRAGMA optimize` → `prune` if `keep` (:99-100) → `raise BackupError(error)` if the blob check
  failed (:101-102) → `return dest`. A good run is exactly "reaches :103 with `error == ""`".
  The natural copy point is after prune, before `return dest`, only when `not error`.
- Callers:
  - `src/cairn/db/migrate.py:56` — pre-migration backup, `check_blobs=False`, no `keep`, no
    `files`. Runs **before** the pending migrations, so on the old schema. Must not get a bucket.
  - `src/cairn/cli/data.py:51` (`cairn backup`) — `keep`, `files`; prints `dest` (:52).
  - `src/cairn/web/routes/admin.py:100` (*Back up now*, "The same function the scheduler runs",
    :97) — catches `BackupError` only; runs in a worker thread (`src/cairn/web/http.py:43-53`).
  - `src/cairn/web/__init__.py:58-64` — `Scheduler(db, backups, interval, keep, files)`;
    `migrate` at :57 just before.
  - `listing`: `cli/data.py:66`, `admin.py:125`, `prune` (:156). `restore`: `cli/data.py:90`.
    `last_runs`: `admin.py:126`.
- `Scheduler.tick` (`backup.py:264-282`): `run(..., keep, files)`; swallows `BackupError`, logs
  any other exception as "backup crashed" (:270-271); then `doors.prune_expired`; then
  `attachments.upkeep` (the 30-day blob sweep, disk only). `due_in` reads
  `max(finished_at) WHERE ok = 1` (:255-257) — a copy failure must leave `ok = 1` (R4).
- `listing` globs `*.db` (:148), so a `<name>.db.partial` download is invisible to it.

## 2. Configuration

- `Settings.load` → `Configuration.from_local(default=DEFAULTS, env=True, prefix="CAIRN", system=/etc/cairn.toml, local=$CAIRN_CONFIG)` (`src/cairn/config.py:79-87`); `build` (:89-115) is the only validation and raises `ConfigError` (:93, :97).
- cmdkit 2.8.0 (`uv.lock`), read from the project's installed copy: `Environ.__init__` takes
  every variable that `startswith("CAIRN")` (`cmdkit/namespace.py:418-420`); `expand` strips
  prefix + 1 and **splits on every underscore**, lower-casing each part (:443-448). So
  `CAIRN_BUCKET_KEY_ID` → `bucket.key.id`, `CAIRN_BUCKET_SECRET_KEY` → `bucket.secret.key`.
  Precedent: `client.ip.header` (`config.py:25`). The TOML twin is a sub-table (`[bucket.key]`).
- Values are coerced (`namespace.py:316-331`): `''`/`null` → None, `true`/`false` → bool,
  digit strings → int (leading zeros lost), float-looking strings (`1e5`, `nan`, `inf`) →
  float. `build` must `str(x or "")` every bucket value; a credential that looks numeric would be
  mangled from the environment (not from TOML). Worth a line in the docs or a test.
- A variable for a key absent from DEFAULTS still lands in the merged config, but reading a key
  absent from every layer raises `AttributeError` (`namespace.py:89-91`), not `ConfigError`: put
  the whole `bucket` group (every key, `""`, region with its default) in `DEFAULTS`.
- cmdkit also honours `<key>_env` / `<key>_eval` variants (`namespace.py:85-87`) — TOML only,
  since the env layer nests the suffix.
- `ConfigError` surfaces from any command's `settings()` call as `cairn: <message>`, exit 2
  (`src/cairn/cli/__init__.py:66-68`, registered :75-80). Every command calls `settings()`
  (init, serve, invite, reset, backup, backups, restore, fixtures), so validating in `build`
  refuses them all, as a missing `CAIRN_SECRET` does — a superset of R2, consistent with today.
- `Settings` is a frozen dataclass whose generated `repr` already includes `secret`
  (`config.py:38-54`): a nested bucket object must mark its secret `field(repr=False)` (R5).
  New fields go after the defaulted ones (:52-54), e.g. `bucket: Bucket | None = None`.
- `config.py:145-146` imports `cairn.web` lazily to avoid a cycle; `bucket.py` imported by
  `config.py` must stay stdlib-only and import nothing from `cairn.web`.
- Tests build settings with `Configuration(default=Namespace(DEFAULTS), test=Namespace(layer))`
  then `Settings.build` (`tests/conftest.py:22-28`; same in `tests/test_site_identity.py:31`,
  `tests/test_foundation.py:35-42`); overrides via `Settings(**{**settings.__dict__, ...})`
  (`conftest.py:28`) — a test can inject a bucket on a 127.0.0.1 fake. Refusal tests:
  `test_foundation.py:26-32` (secret), `test_site_identity.py:130-158` (message names the
  variable; a `cairn serve` subprocess exits 2 with it on stderr).

## 3. Tests pinning today's behaviour (R1)

- `tests/test_foundation.py:95-117` — backup, prune to `keep`, no `.partial`, restore, bad file.
- `tests/test_review.py:96-108` — missing blob fails the run, retention still prunes;
  `:111-134` — scheduler runs at once when due, `due_in` after success/failed tries;
  `:190-` — restore sets `-wal`/`-shm` aside.
- `tests/test_attachments.py:675-701` — run checks every blob the copy names, corrupted/missing,
  "The last backup failed" on `/admin/system`; `:704-745` — 30-day sweep; `:748-777` —
  `Restore.main([...])` with `CAIRN_DATA` env + `settings.cache_clear()`, warning text.
- `tests/test_search_upkeep.py:552-595` — restored backup answers alike; restore + migrate + app.
- `tests/test_auth.py:159-164` — `/admin/system` and *Back up now* via the `admin`/`browser`
  fixtures. Migration tests slice `migrate.available()` (`test_attachments.py:782`,
  `test_team_field.py:86`, `test_field_activity.py:50`) and filter `INSERT INTO "backup_run"`
  lines, so a new `010` doesn't disturb them.
- "No connection" (R1): nothing in `src/` opens a socket today (no `http.client`/`urllib`/`socket`
  use). Litestar's `TestClient` uses an in-process transport
  (`litestar/testing/client/sync_client.py:78`), so a test can patch `socket.socket.connect`
  (and `socket.create_connection`) to raise, then run `backup.run`, `Scheduler.tick`,
  `cairn backups`/`Restore.main` and fetch `/admin/system` with `settings.bucket is None`.
  Pair it with "None by construction": no bucket object exists unless `bucket.name` is set.

## 4. Migrations and `backup_run`

- Newest: `src/cairn/db/migrations/009_search.sql`; next is `010_<name>.sql`, matching
  `^(\d{3})_[a-z0-9_]+\.sql$` and contiguous (`src/cairn/db/migrate.py:22`, :39-41). Header
  style: `-- Cairn's schema, version N: …` then "Additive only: …" (`005_theme_and_trash.sql:1-3`).
- `ALTER TABLE … ADD COLUMN` on STRICT tables is precedent: `002_option_archive.sql:6`,
  `005_theme_and_trash.sql:7,13` (with a CHECK), `007_team_field.sql:33`. SQLite requires a
  non-NULL default for `NOT NULL` — `copy_error TEXT NOT NULL DEFAULT ''` is fine.
  `test_foundation.py:45-60` asserts every table stays STRICT.
- `backup_run` (`001_initial.sql:61-69`): id, file, started_at, finished_at, bytes, ok, error.
  Read by `last_runs` (`SELECT *`, `backup.py:205-206`), `due_in` (:255-257), `backups.html`
  (`runs[0]`: ok/finished_at/file/bytes/error), the smoke (`tests/browser/smoke.py:1262`).
- **Ordering hazard:** the pre-migration `run` executes on the pre-010 schema, so
  `_record_start`/`_record_finish` must keep their current column lists; the copy's result is a
  separate `UPDATE` issued only when a bucket is passed (never from `migrate`).

## 5. Admin → System

- Route `system` (`admin.py:90-92`) and `back_up_now` (:95-106) both render
  `_system_context` (:109-129): database, size, wal_size, schema, counts, backups, runs,
  interval, keep. Bucket status (endpoint, name, last copy) belongs here, from `config` and
  `backup_run`.
- `templates/admin/system.html`: Database card (:8-18), Backups card (:20-35) including
  `admin/backups.html` (:34), which is also the `hx-target="#backups"` fragment *Back up now*
  swaps (`backups.html:3`). A last-copy line placed inside `backups.html` refreshes after
  *Back up now*; one in `system.html` does not.

## 6. Docs (R9)

- `docs/deploy.md`: intro says sections 2, 4, 5, 6 apply to both runtimes (:6-7); **Without a
  container** (:36-75); settings table (:79-89) and image-set variables (:91-92); **5. Backups,
  and a restore drill** (:154-199): local drill (:169-176, unchanged per GOAL), real restore
  (:178-199); **6. Moving to another server** (:201-212).
- What R9 replaces (the "copy off by hand" advice):
  - `docs/deploy.md:165-167` — "…not against losing the disk. Copy one off the server now and
    then (from the host, the volume's `_data/backups/` directory under Docker's volume path)."
  - `docs/deploy.md:72-73` — "The backups to copy off the server are in
    `/var/lib/cairn/backups/`." (systemd path).
  - `README.md:67-71` ("Moving servers is a file copy…") is moving, not off-site copy; keep it,
    perhaps add the bucket as the alternative.
- `README.md` settings table `:41-53`; commands line `:57-58` (`restore <file>` → add option).
- `docs/architecture.md` map: a code block, `├── name.py` padded to column 25, a one-line role
  (`:8` config, `:22` backup, `:23` files); a new top-level `bucket.py` row goes beside them.
  Prose on attachments/backups at `:127-137`, schema changes `:53-54`.
- TLS/egress: `Dockerfile` is `python:3.14-slim` both stages (no explicit `ca-certificates`;
  the official slim image is believed to ship it — confirm with a build, offline here).
  `deploy/cairn.service:43-53` hardening has no `IPAddressDeny`, `RestrictAddressFamilies` or
  `PrivateNetwork`, so outbound HTTPS is allowed; `ProtectSystem=strict` leaves `/etc/ssl`
  readable.

## 7. `files.py` `Store` for restore-from-bucket

- `Store.incoming(cap)` (`src/cairn/files.py:347-353`) → `Incoming.write` streams, hashes,
  enforces `cap` (aborts + `TooLarge` past it, :307-317) → `finish` fsyncs, returns `Received`
  (sha256, bytes, mime, partial) (:319-323) → `keep` renames into `files/<aa>/<sha>` under the
  **computed** hash, durably (:367-380), leaving the partial for `drop` if already stored
  (:382-383). Reusable unchanged, synchronous (don't use the async `receive`, :355-365).
- Caveats: `keep` never checks the name you expected — compare `received.sha256` with the
  backup's `blob.sha256` first and `drop` a mismatch (report "corrupted"), else it lands as a
  stray under its real hash. Use the blob row's `bytes` as `cap`, not `CAIRN_MAX_UPLOAD`
  (which may have been lowered since). `detect`'s mime is unused here.
- Upload side: `Store.path(sha)` (:339-342) and `has` give the file to stream; the list to copy
  is `SELECT sha256, bytes FROM blob` on the backup copy (as `attachments.verify`,
  `src/cairn/db/attachments.py:258-268`, and `check_files` do).
- The backup file itself has no Store analogue: download to `backups/<name>.db.partial`, `check`,
  rename — the `run` pattern (`backup.py:66-81`); then the existing `restore` (`:163-185`) and
  the CLI's migrate + verify tail (`cli/data.py:90-109`).

## Implications for the plan

1. Copy only inside `run`, after prune, when `bucket` is given and the run is good; catch every
   copy exception there (`tick` logs non-`BackupError` as a crash; admin and CLI catch only
   `BackupError`) and record it with a separate `UPDATE` — never in `_record_start/_finish`.
2. Pass the bucket from the scheduler, `cairn backup` and *Back up now*; never from `migrate`.
3. `DEFAULTS["bucket"]` holds every key; `build` coerces with `str(... or "")`, validates
   all-or-name-only, and raises `ConfigError` naming the missing `CAIRN_BUCKET_*`; secret is
   `repr=False`. Env names follow underscore nesting (`CAIRN_BUCKET_KEY_ID` = `[bucket.key] id`).
4. Migration `010_*.sql`: two `ADD COLUMN`s on `backup_run`, header "Additive only".
5. Put the last-copy line in `admin/backups.html` so *Back up now* refreshes it.
6. Restore-from-bucket: download the backup (partial + check), then missing blobs through
   `incoming`/`finish`/hash compare/`keep`, then the unchanged local restore. Decide whether a
   missing/corrupt blob warns (as the local restore does) or refuses.
7. Two copies can race (scheduler vs. `cairn backup` in another process): HEAD-then-PUT may PUT
   the same immutable blob twice. Same bytes, but strictly an overwrite under R6; an in-process
   lock covers the server, and the plan should state the cross-process case.
8. Docs: replace `deploy.md:165-167` and `:72-73`; add rows to both settings tables; add
   `bucket.py` to the architecture map; amend § Invariants 5 in the same commit.
