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
| `CAIRN_DATA` | `/var/lib/cairn` | Holds `cairn.db` and `backups/` |
| `CAIRN_SECRET` | — | Signs sessions and tokens; required outside development |
| `CAIRN_BASE_URL` | `http://127.0.0.1:8000` | Used to build door links |
| `CAIRN_BACKUP_INTERVAL` | `6h` | How often the scheduler backs up; `0` turns it off |
| `CAIRN_BACKUP_KEEP` | `30` | How many backups to keep |
| `CAIRN_TRUSTED_PROXIES` | `127.0.0.1` | Peers whose forwarded headers are trusted |
| `CAIRN_CLIENT_IP_HEADER` | — | A header with the visitor's address (`CF-Connecting-IP` behind Cloudflare) |

## Commands

`cairn init`, `serve`, `invite --email <addr> [--admin]`, `reset --email <addr>`, `backup`,
`backups`, `restore <file>`; `cairn -h` for the rest.

## Deploying, backups, moving servers

[docs/deploy.md](docs/deploy.md): the container, its volume and settings, the first admin, a
restore drill. Moving servers is a file copy: stop the old one, `cairn restore` its newest
backup on the new one, start. [docs/architecture.md](docs/architecture.md) maps the code.

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run pytest
```
