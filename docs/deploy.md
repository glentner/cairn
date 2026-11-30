# Deploying Cairn

Cairn is one container: one Python process that owns one SQLite file. These steps put it at
`https://cairn.lentner.io` with Coolify on a VPS and Cloudflare in front; any host that runs a
Dockerfile with a persistent volume works the same way.

## What the image is

- `python:3.14-slim`, dependencies from `uv.lock`, running as the non-root user `cairn`
  (uid 10001).
- `cairn serve`: one uvicorn worker on `0.0.0.0:8000`.
- `VOLUME /var/lib/cairn`: the database (`cairn.db`, with its `-wal` and `-shm` files) and
  `backups/`. **This must be a persistent volume on local disk**, never a network filesystem.
- `HEALTHCHECK` on `GET /healthz`, which answers `{"status": "ok", "schema": N}` once the
  database is open and migrated.
- On start the app applies any new migrations; if the database already holds data it writes
  a backup first.

## 1. Make the app in Coolify

1. **New resource → Application** from the `glentner/cairn` repository, branch `main`.
2. **Build pack:** Dockerfile (the one at the repo root).
3. **Port:** `8000`. **Domain:** `https://cairn.lentner.io`.
4. **Persistent storage:** add a volume mounted at `/var/lib/cairn`. A named volume is
   easiest: Docker gives it the image's ownership (`cairn`) on first use. If you use a bind
   mount instead, `chown 10001:10001` the host directory first.
5. **One replica.** Never scale Cairn out: two processes with two schedulers would each take
   backups, and SQLite's single file is the whole point. (During a deploy Coolify may start
   the new container before stopping the old one for a few seconds; SQLite's file locking
   keeps that safe on one host.)
6. **Health check:** Coolify can use the image's own, or set path `/healthz`, port `8000`.
7. **Auto deploy** on push to `main`, if you want every push to go live.

## 2. Environment variables

| Variable | Set it to | What it does |
|---|---|---|
| `CAIRN_SECRET` | a long random string (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) | Signs session cookies, API tokens and door passes. **Required**: the app refuses to start without it. Changing it signs everyone out. Keep it in Coolify's secrets, never in the repo. |
| `CAIRN_BASE_URL` | `https://cairn.lentner.io` | The start of every door link Cairn shows. |
| `CAIRN_TRUSTED_PROXIES` | `*` | Whose `X-Forwarded-For` uvicorn believes. `*` is right only because the container's port is reachable solely through Coolify's proxy on the Docker network; if you publish port 8000 on the host, list the proxy's address instead. |
| `CAIRN_CLIENT_IP_HEADER` | `CF-Connecting-IP` | The header holding the visitor's real address behind Cloudflare, used for rate limits. |
| `CAIRN_BACKUP_INTERVAL` | `6h` (default) | How often the scheduler backs up (`30m`, `6h`, `1d`; `0` turns it off). |
| `CAIRN_BACKUP_KEEP` | `30` (default) | How many backups to keep; older ones are deleted after each good backup. |
| `CAIRN_MAX_UPLOAD` | `25MB` (default) | The largest attachment Cairn stores; bigger uploads are refused while they stream in. |

Already set by the image, leave alone: `CAIRN_DATA=/var/lib/cairn`, `CAIRN_SERVER_HOST=0.0.0.0`,
`CAIRN_SERVER_PORT=8000`. `CAIRN_MODE` defaults to `production`, which keeps cookies `Secure`.

## 3. Cloudflare

Proxy the `cairn` record (orange cloud) and use SSL mode **Full (strict)**, as for the other
lentner.io apps. Nothing in Cairn needs caching; Cloudflare's defaults leave HTML alone.

## 4. The first admin

Nothing is seeded. Once the app is up, open a terminal in the container (Coolify → the app →
**Terminal**) and run:

```sh
cairn invite --email you@example.org --admin
```

It prints a link and an 8-digit code. Open the link, enter the same email and the code,
then choose a username, your name and a password. From then on, invite people from
**Admin → People**: type their email, press *Invite*, and send them the copied message
yourself. Nothing is ever emailed by Cairn.

If you lock yourself out, `cairn reset --email you@example.org` in the container terminal
prints a reset door the same way.

## 5. Backups, and a restore drill

The scheduler writes `/var/lib/cairn/backups/<UTC timestamp>.db` every interval, each made by
`VACUUM INTO`, checked with `PRAGMA quick_check`, then renamed into place. **Admin → System**
shows the last result and has *Back up now*. From the container terminal:

```sh
cairn backup                 # take one now
cairn backups                # list them, newest first
```

The backups sit on the same volume as the database: they protect against bad writes and make
moving easy, not against losing the disk. Copy one off the server now and then (from the
host, the volume's `_data/backups/` directory under Docker's volume path).

**Drill** (safe on the live container: it restores into a scratch directory):

```sh
CAIRN_DATA=/tmp/drill cairn restore /var/lib/cairn/backups/<newest>.db
# → restored <file> to /tmp/drill/cairn.db: schema N, P people, Q projects, T tasks
```

The counts should match **Admin → System**. Delete `/tmp/drill` afterwards.

## 6. Moving to another server

1. Stop the app on the old server (so nothing writes after the last backup), then run
   `cairn backup` once more, or take the newest file from `backups/`. **Attachments' files
   live in `files/` next to the database (`/var/lib/cairn/files/`), not inside the backup,
   and must move with it**: copy `files/` (or the whole volume) to the new server too;
   `cairn restore` then says whether every file the backup names is there.
2. Make the app on the new server as above, with the **same `CAIRN_SECRET`** (or everyone signs
   in again), and don't start it yet.
3. Put the backup in the new volume and restore it: `cairn restore <file>` checks it, sets any
   existing database aside, and copies it to `/var/lib/cairn/cairn.db`.
4. Start the app and point DNS at it.

## What wasn't checked before the first deploy

The image was first built by Coolify: the machine Cairn was written on has no Docker. Checked
locally instead: the wheel builds and carries the templates, static files and migrations;
installed into a fresh environment it runs `cairn init` and `cairn serve` in production mode
and answers `/healthz`, `/login` and `/static/`. Not checked: the image build itself, the
non-root user's access to a freshly created volume, the `HEALTHCHECK` command, and the
forwarded-address settings behind the real proxy and Cloudflare (check **Admin → System**
loads and sign-in works through `https://cairn.lentner.io`).
