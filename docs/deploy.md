# Deploying Cairn

Cairn is one Python process that owns one SQLite file. It ships as a container, and any host
that runs a Dockerfile with a persistent volume will do. These steps use one worked setup, Coolify
on a VPS with Cloudflare in front, at `https://cairn.example.org`; put your own domain wherever it
appears. To run it as a systemd service instead, see **Without a container**, after section 1.
Sections 2, 4, 5 and 6 apply to both.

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

## 1. Make the app (in Coolify)

1. **New resource → Application** from your copy of this repository, branch `main`.
2. **Build pack:** Dockerfile (the one at the repo root).
3. **Port:** `8000`. **Domain:** `https://cairn.example.org`.
4. **Persistent storage:** add a volume mounted at `/var/lib/cairn`. A named volume is
   easiest: Docker gives it the image's ownership (`cairn`) on first use. If you use a bind
   mount instead, `chown 10001:10001` the host directory first.
5. **One replica.** Never scale Cairn out: two processes with two schedulers would each take
   backups, and SQLite's single file is the whole point. (During a deploy Coolify may start
   the new container before stopping the old one for a few seconds; SQLite's file locking
   keeps that safe on one host.)
6. **Health check:** Coolify can use the image's own, or set path `/healthz`, port `8000`.
7. **Auto deploy** on push to `main`, if you want every push to go live.

## Without a container

[`deploy/cairn.service`](../deploy/cairn.service) is an example systemd unit. Its comments say
what each line does and mark the lines a site changes. It assumes:

- **Cairn installed with its own Python 3.14** at the path in `ExecStart` (`/opt/cairn/.venv` in
  the example). The interpreter must live outside `/home` and `/root`, which the unit hides.
- **A system user `cairn`** with no login. systemd makes `/var/lib/cairn` for it, which holds what
  the container's volume holds, and must be on local disk.
- **`/etc/cairn/cairn.env`**, owned by root, group `cairn`, mode `0640`, holding the settings of
  section 2 (at least `CAIRN_SECRET` and `CAIRN_BASE_URL`) as plain `VAR=value` lines: no quotes
  and no spaces, since both systemd and the shell below read it. `/etc/cairn.toml`, if it exists,
  is read too.
- **A reverse proxy on the same host** that terminates TLS for `https://cairn.example.org` and
  passes requests to `127.0.0.1:8000` with an `X-Forwarded-For` header, the only forwarded
  header Cairn reads. Let it accept request bodies a little over `CAIRN_MAX_UPLOAD` (Cairn allows
  64 KB for the form around a file), so that Cairn, not the proxy, refuses a file that is too
  big.
- **`CAIRN_TRUSTED_PROXIES` names that proxy.** Its default, `127.0.0.1`, already is the address
  of a proxy on the same host. Leave `CAIRN_CLIENT_IP_HEADER` unset unless a CDN sits in front,
  as in section 3.

`systemctl enable --now cairn` starts it, `curl -s http://127.0.0.1:8000/healthz` checks it, and
`journalctl -u cairn` shows its log.

Where sections 4 to 6 say to use the container's terminal, open a shell on the host as `cairn`
with the environment file loaded, and run their commands there as written, the drill's
`CAIRN_DATA=/tmp/drill` included:

```sh
sudo -u cairn sh
set -a; . /etc/cairn/cairn.env; set +a
PATH=/opt/cairn/.venv/bin:$PATH
cairn invite --email you@example.org --admin
```

The container-only steps translate directly. The backups to copy off the server are in
`/var/lib/cairn/backups/`. A real restore is `systemctl stop cairn` from your own shell, then
`cairn restore /var/lib/cairn/backups/<file>.db` in the `cairn` shell, then `systemctl start
cairn`.

## 2. Environment variables

| Variable | Set it to | What it does |
|---|---|---|
| `CAIRN_SECRET` | a long random string (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) | Signs session cookies, API tokens and door passes. **Required**: the app refuses to start without it. Changing it signs everyone out. Keep it in Coolify's secrets (or the environment file), never in the repo. |
| `CAIRN_BASE_URL` | `https://cairn.example.org` | The start of every door link Cairn shows. |
| `CAIRN_TRUSTED_PROXIES` | `*`, or the proxy's Docker network CIDR | The peers whose forwarded headers Cairn believes: addresses or CIDRs, comma-separated, or `*` for any. From anyone else, the peer's own address is the client's. See **The client's address**, below. |
| `CAIRN_CLIENT_IP_HEADER` | `CF-Connecting-IP` | The header holding the visitor's real address behind Cloudflare, used for rate limits; believed only from a trusted proxy. |
| `CAIRN_BACKUP_INTERVAL` | `6h` (default) | How often the scheduler backs up (`30m`, `6h`, `1d`; `0` turns it off). |
| `CAIRN_BACKUP_KEEP` | `30` (default) | How many backups to keep; older ones are deleted after each good backup. |
| `CAIRN_MAX_UPLOAD` | `25MB` (default) | The largest attachment Cairn stores; bigger uploads are refused while they stream in. |
| `CAIRN_SITE_NAME` | `Cairn` (default), or a short name such as `Lab` | This site's name, shown as given: the installed app's name (Dock, Cmd-Tab, a phone's home screen), the end of every page title, and the sidebar's header. Set it when people use more than one Cairn, so their copies can be told apart. |
| `CAIRN_SITE_COLOUR` | unset (default: Cairn's own red-orange capstone), or one of `sky`, `lilac`, `rose`, `peach`, `butter`, `mint`, `sage`, `teal`, `lavender`, `coral`, `sand`, `slate` | The colour of the capstone in this site's app icons: the favicon, the touch icon and the installed app's icons. Give each of your sites a different one. Any other value stops the server at start, with a message listing these. An app already installed keeps the icon it was added with; add it again to see a new colour. |
| `CAIRN_BUCKET_NAME` | unset (default), or your bucket's name | An S3-compatible bucket each good backup is copied to, with every attachment file it names. Setting it turns the copy on, and the endpoint and the key's id and secret are then required: with only some of them set, the app refuses to start and names the missing ones. |
| `CAIRN_BUCKET_ENDPOINT` | `https://bucket.example.org` | The URL of the bucket's service. Cairn addresses the bucket by path, `<endpoint>/<bucket>/<key>`. |
| `CAIRN_BUCKET_REGION` | `us-east-1` (default), or the bucket's region | The region the requests are signed for, as the provider names it. |
| `CAIRN_BUCKET_KEY_ID` | the access key's id | The access key Cairn signs its requests with. |
| `CAIRN_BUCKET_KEY_SECRET` | the access key's secret | Signs the requests; it is never sent, shown or logged. Keep it with `CAIRN_SECRET`, never in the repo. |

Already set by the image, leave alone: `CAIRN_DATA=/var/lib/cairn`, `CAIRN_SERVER_HOST=0.0.0.0`,
`CAIRN_SERVER_PORT=8000`. The example unit sets `CAIRN_DATA` and its address the same way. `CAIRN_MODE` defaults to `production`, which keeps cookies `Secure`.

## 3. Cloudflare

Proxy the `cairn` record (orange cloud) and use SSL mode **Full (strict)**. Nothing in Cairn
needs caching; Cloudflare's defaults leave HTML alone.

### The client's address

Sign-in, doors, and wrong keys at the token exchange and at `/mcp` are rate-limited per client
address (and sign-in per account too). At the token exchange and `/mcp` only wrong keys count: a
right key costs nothing, and wrong keys sent all at once meet the same limit as keys sent one
at a time. Cairn reads the address itself (`cairn serve` turns uvicorn's own forwarded-header rewrite
off): when the connection comes from a trusted proxy (`CAIRN_TRUSTED_PROXIES`) it believes
`CF-Connecting-IP` (`CAIRN_CLIENT_IP_HEADER`); from anyone else it uses the peer's address.

**Required for that header to be trustworthy: the origin accepts connections only from
Cloudflare.** Either the proxy or the host firewall allows only
[Cloudflare's published ranges](https://www.cloudflare.com/ips/), or Cloudflare
**Authenticated Origin Pulls** (mTLS) is on and the proxy requires it. A Cloudflare Origin
Certificate on its own is not enough: it only encrypts the Cloudflare-to-origin hop and does
not stop anyone connecting to the server's address directly and sending their own
`CF-Connecting-IP`.

**How to check:** from a machine outside the server (not through Cloudflare), ask the server
directly for the site; this must fail or be refused:

```sh
curl -sk --resolve cairn.example.org:443:<server IP> https://cairn.example.org/healthz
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
however the name is typed), so passwords can't be guessed quickly; the door, token-exchange and
`/mcp` limits, which are per address, are the ones that weaken.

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

## What CI checks, and what only a deploy can

CI builds the image on every pull request, so a broken `Dockerfile` never reaches `main`. The
suite also starts Cairn the way the example unit does, and CI's Linux runner checks the unit
with `systemd-analyze verify`. What
only a real deploy shows: that the volume is writable by `cairn` (uid 10001), that the
`HEALTHCHECK` passes behind your proxy, and that the client's address arrives as expected. After
a first deploy, check that **Admin → System** loads and shows a backup, that sign-in works through
your domain, and run the origin check under **The client's address**.
