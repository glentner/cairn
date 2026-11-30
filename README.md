# Cairn

A soft, self-hosted task tracker for a small committee: projects on the left, a list in the
middle, a task's detail on the right. One Python process, one SQLite file.

A cairn is a stack of stones that marks the trail for whoever comes next.

## Run it locally

```sh
uv sync
export CAIRN_MODE=development CAIRN_DATA=./data
uv run cairn init
uv run cairn serve            # http://127.0.0.1:8000
```

## Settings

Environment variables (`CAIRN_*`) win over `cairn.toml`, which wins over the defaults.

| Variable | Default | What it does |
|---|---|---|
| `CAIRN_MODE` | `production` | `development` relaxes the secret and `Secure` cookies on plain http |
| `CAIRN_DATA` | `/var/lib/cairn` | Holds `cairn.db`, `backups/` and `files/` (attachments) |
| `CAIRN_SECRET` | — | Signs sessions and tokens; required outside development |
| `CAIRN_BASE_URL` | `http://127.0.0.1:8000` | Used to build door links |
| `CAIRN_BACKUP_INTERVAL` | `6h` | How often the scheduler backs up; `0` turns it off |
| `CAIRN_BACKUP_KEEP` | `30` | How many backups to keep |
| `CAIRN_TRUSTED_PROXIES` | `127.0.0.1` | Peers (addresses or CIDRs, or `*`) whose forwarded headers are believed |
| `CAIRN_CLIENT_IP_HEADER` | — | A header with the visitor's address (`CF-Connecting-IP` behind Cloudflare) |
| `CAIRN_MAX_UPLOAD` | `25MB` | The largest attachment Cairn stores |

## Commands

`cairn init`, `serve`, `invite --email <addr> [--admin]`, `reset --email <addr>`, `backup`,
`backups`, `restore <file>`, `fixtures`; `cairn -h` for the rest.

`cairn fixtures` fills a development database (`CAIRN_MODE=development`) with a made-up
committee to click around in, and prints who can sign in and their password. It refuses a
database that already has people unless `--force`.

## Deploying, backups, moving servers

[docs/deploy.md](docs/deploy.md): the container, its volume and settings, the first admin, a
restore drill. Moving servers is a file copy: stop the old one, copy its newest backup **and
its `files/` directory** (attachments, which the backup doesn't hold) to the new one,
`cairn restore` the backup there, start. [docs/architecture.md](docs/architecture.md) maps the code;
[docs/api.md](docs/api.md) and [docs/mcp.md](docs/mcp.md) are for programs and models.

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

**Smoke:** `uv run python -m tests.browser.smoke [--shots DIR]` runs §5's acceptance path
(steps 1–12) in headless Chromium on 127.0.0.1:8788–8790 and prints PASS or FAIL per step
(`uv run playwright install chromium` once).
