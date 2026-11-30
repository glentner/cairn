# Deploying Cairn

Cairn is one container: one Python process that owns one SQLite file. These steps put it at
`https://cairn.lentner.io` with Coolify on a VPS and Cloudflare in front; any host that runs a
Dockerfile with a persistent volume works the same way.

## What the image is

- `python:3.14-slim`, dependencies from `uv.lock`, running as the non-root user `cairn`
  (uid 10001).
- `cairn serve`: one uvicorn worker on `0.0.0.0:8000`.
- `VOLUME /var/lib/cairn`: the database (`cairn.db`, with its `-wal` and `-shm` files),
  `backups/`, and `files/` (attachments). **This must be a persistent volume on local disk**, never a network filesystem.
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
| `CAIRN_TRUSTED_PROXIES` | `*`, or the proxy's Docker network CIDR | The peers whose forwarded headers Cairn believes: addresses or CIDRs, comma-separated, or `*` for any. From anyone else, the peer's own address is the client's. See **The client's address**, below. |
| `CAIRN_CLIENT_IP_HEADER` | `CF-Connecting-IP` | The header holding the visitor's real address behind Cloudflare, used for rate limits; believed only from a trusted proxy. |
| `CAIRN_BACKUP_INTERVAL` | `6h` (default) | How often the scheduler backs up (`30m`, `6h`, `1d`; `0` turns it off). |
| `CAIRN_BACKUP_KEEP` | `30` (default) | How many backups to keep; older ones are deleted after each good backup. |
| `CAIRN_MAX_UPLOAD` | `25MB` (default) | The largest attachment Cairn stores; bigger uploads are refused while they stream in. |

Already set by the image, leave alone: `CAIRN_DATA=/var/lib/cairn`, `CAIRN_SERVER_HOST=0.0.0.0`,
`CAIRN_SERVER_PORT=8000`. `CAIRN_MODE` defaults to `production`, which keeps cookies `Secure`.

## 3. Cloudflare

Proxy the `cairn` record (orange cloud) and use SSL mode **Full (strict)**, as for the other
lentner.io apps. Nothing in Cairn needs caching; Cloudflare's defaults leave HTML alone.

### The client's address

Sign-in, doors, API tokens and wrong keys at `/mcp` are rate-limited per client address (and
sign-in per account too). Cairn reads the address itself (`cairn serve` turns uvicorn's own forwarded-header rewrite
off): when the connection comes from a trusted proxy (`CAIRN_TRUSTED_PROXIES`) it believes
`CF-Connecting-IP` (`CAIRN_CLIENT_IP_HEADER`); from anyone else it uses the peer's address.

**Required for that header to be trustworthy: the origin accepts connections only from
Cloudflare.** Either the proxy or the host firewall allows only
[Cloudflare's published ranges](https://www.cloudflare.com/ips/), or Cloudflare
**Authenticated Origin Pulls** (mTLS) is on and the proxy requires it. A Cloudflare Origin
Certificate on its own is not enough: it only encrypts the Cloudflare-to-origin hop and does
not stop anyone connecting to the server's address directly and sending their own
`CF-Connecting-IP`. The live server already restricts its proxy to Cloudflare; nothing to
change there.

**How to check:** from a machine outside the server (not through Cloudflare), ask the server
directly for the site; this must fail or be refused:

```sh
curl -sk --resolve cairn.lentner.io:443:<server IP> https://cairn.lentner.io/healthz
```

If it answers `{"status": "ok", …}`, the origin is open.

**With the origin closed,** `CAIRN_TRUSTED_PROXIES=*` is fine under Coolify: the container's
port isn't published on the host, so only Coolify's proxy, on its Docker network, can reach it.
Naming that network is the tidier equivalent: `docker network inspect coolify` on the host
shows its subnet (for example `10.0.1.0/24`); set `CAIRN_TRUSTED_PROXIES` to it. If you ever
publish port 8000 on the host, `*` is no longer fine: use the subnet.

**If the origin is open,** Cairn still works, but anyone who reaches the server directly can
send a different `CF-Connecting-IP` with every attempt, so the per-address limits can be
dodged. The per-account sign-in limit still holds (ten tries per person per five minutes,
however the name is typed), so passwords can't be guessed quickly; the door and token limits,
which are per address, are the ones that weaken.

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

**A real restore** (putting a backup back as the live database) needs the app stopped, which
also stops its terminal, so it runs from outside the app. `cairn restore` checks the backup,
sets the current database aside (with its `-wal` and `-shm` files) as
`cairn.db.before-restore-<stamp>`, and copies the backup into place.

1. In Coolify, **Stop** the app (one replica, so nothing else is writing).
2. On the host, find the volume and the image: `docker volume ls` (the volume Coolify made for
   `/var/lib/cairn`) and `docker images` (the app's image, newest tag).
3. Restore from a one-off container on the same image and volume (it runs as `cairn`, which
   owns the volume; restore signs nothing, so any secret will do):

   ```sh
   docker run --rm -v <volume>:/var/lib/cairn -e CAIRN_SECRET=restore-only <image> \
     cairn restore /var/lib/cairn/backups/<file>.db
   ```

   Or, without a container, copy on the host into the volume's `_data` directory (find it with
   `docker volume inspect <volume>`): move `cairn.db`, `cairn.db-wal` and `cairn.db-shm` aside
   together, copy the backup in as `cairn.db`, and `chown 10001:10001` it. This skips the
   backup's check; prefer the container.
4. **Start** the app in Coolify. It migrates the restored database if it is older, and
   **Admin → System** shows its counts.

## 6. Moving to another server

1. Take a last backup on the old server (*Back up now*, or `cairn backup` in its terminal),
   then stop the app there, so nothing writes after it. **Copy that backup and the `files/`
   directory together**: attachments' bytes live in `files/` next to the database
   (`/var/lib/cairn/files/`), not inside the backup. Copying the whole volume does both.
2. Make the app on the new server as above, with the **same `CAIRN_SECRET`** (or everyone signs
   in again), and don't start it yet.
3. Put the backup and `files/` in the new volume and restore as in **A real restore** above
   (step 3): `cairn restore <file>` checks it, sets any existing database aside, copies it to
   `/var/lib/cairn/cairn.db`, and says whether every file the backup names is in `files/`.
4. Start the app and point DNS at it.

## What wasn't checked before the first deploy

The image was first built by Coolify: the machine Cairn was written on has no Docker. Checked
locally instead: the wheel builds and carries the templates, static files and migrations;
installed into a fresh environment it runs `cairn init` and `cairn serve` in production mode
and answers `/healthz`, `/login` and `/static/`. Not checked: the image build itself, the
non-root user's access to a freshly created volume, the `HEALTHCHECK` command, and the
forwarded-address settings behind the real proxy and Cloudflare (check **Admin → System**
loads and sign-in works through `https://cairn.lentner.io`, and run the origin check under
**The client's address**).
