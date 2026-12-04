<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/cairn-dark.svg">
    <img alt="Cairn" src="docs/images/cairn-light.svg" width="313">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/glentner/cairn/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/glentner/cairn/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-blue"></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-blue">
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-one%20container-6e6459">
</p>

<p align="center"><em>A soft, self-hosted project tracker for small teams.</em></p>

## What is Cairn

Cairn is a shared place for a small team's work: projects in a sidebar, each one a list of tasks
in sections, a task's detail in a pane beside the list, and the same project as a board or a
timeline graph when that reads better. Tasks can live in more than one project, wait on one
another and carry custom fields; teams own work together, and every change is logged. Under the
hood it is one Python process and one SQLite file: a Litestar server renders the HTML, htmx keeps
it live, and the data is plain SQL with no ORM and no front-end build. It ships as one container
(or a systemd unit), backs itself up on a schedule, to an S3-compatible bucket if you give it one,
and speaks a JSON API and an MCP server, so programs and AI assistants work in it with a person's
own rights.

Cairn is for a team of a handful to a few dozen people who share work across several projects: a
research group, a club, a volunteer organisation, a small company, the committee behind an event.
It does what such a team would otherwise rent a hosted tracker for, and runs as one container on a
server you control, with nothing sent anywhere else.

It has projects (public or private), sections, tasks that live in more than one project, teams
that own work together, custom fields of eight types, lists each person can sort their own way
and split into lanes inside each section, by owning team, assignee or a single-select, person or
team field, folding away any section or lane, opening a task to show its subtasks beneath it
as rows of their own, to any depth, dragging any column to the width they want, and drawing as
a board, a column of cards per section, or per value when grouped, that a card drags between, or, on a
wide screen, as a graph, the tasks on a timeline by due date with arrows for what waits on what, a task dragged to another day (all remembered for each person across devices, with a
default view, widths and List, Board or Graph included, the project's editors set), tasks that wait on other tasks (what blocks a task and what it blocks, in its
pane), milestones (a task marked as the end of a stretch of work, drawn with a diamond for its
checkbox and how much of the work it waits on is done), scoped editing with
an activity log,
attachments and links, a search palette (Cmd/Ctrl+K, or the Search control) that finds tasks,
projects, people, teams and comments as you type, a page for each person with their teams and
open tasks, invite links bound to an email, scheduled backups, a JSON API and an MCP
server for assistants. It works on a phone and installs to the home screen.

Cairn began as the tracker for one conference's organising committee, which is still a fine use
for it; nothing in it is specific to conferences.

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
| `CAIRN_BACKUP_KEEP` | `30` | How many backups to keep; the one taken before a migration is kept apart, until deleted by hand |
| `CAIRN_TRUSTED_PROXIES` | `127.0.0.1` | Peers (addresses or CIDRs, or `*`) whose forwarded headers are believed |
| `CAIRN_CLIENT_IP_HEADER` | — | A header with the visitor's address (`CF-Connecting-IP` behind Cloudflare) |
| `CAIRN_MAX_UPLOAD` | `25MB` | The largest attachment Cairn stores |
| `CAIRN_SITE_NAME` | `Cairn` | This site's name, as given: the installed app's name, the end of every page title, the sidebar's header |
| `CAIRN_SITE_COLOUR` | — | The app icon's capstone: one of `sky`, `lilac`, `rose`, `peach`, `butter`, `mint`, `sage`, `teal`, `lavender`, `coral`, `sand`, `slate`; anything else stops the server at start |
| `CAIRN_BUCKET_NAME` | — | An S3-compatible bucket to copy each good backup to, with the files it names; unset, backups stay on the disk |
| `CAIRN_BUCKET_ENDPOINT` | — | The bucket's service, as a URL (`https://bucket.example.org`); required with a bucket |
| `CAIRN_BUCKET_REGION` | `us-east-1` | The bucket's region, as its provider names it |
| `CAIRN_BUCKET_KEY_ID` | — | The access key's id; required with a bucket |
| `CAIRN_BUCKET_KEY_SECRET` | — | The access key's secret; required with a bucket, never shown or logged |

The bucket is for losing the disk: with one set, each good backup and every attachment file it
names are copied off the server, and `cairn restore --bucket <name>` brings the site back from
there ([docs/deploy.md](docs/deploy.md), *Off the server: a bucket*).

## Commands

`cairn init`, `serve`, `invite --email <addr> [--admin]`, `reset --email <addr>`, `backup`,
`backups`, `restore [--bucket] <file>`, `fixtures`; `cairn -h` for the rest.

`cairn fixtures` fills a development database (`CAIRN_MODE=development`) with a made-up
team (a conference's organisers) to click around in, and prints who can sign in and their password. It refuses a
database that already has people unless `--force`.

## Deploying, backups, moving servers

[docs/deploy.md](docs/deploy.md): the container, its volume and settings, the first admin, a
restore drill, and an example systemd unit ([deploy/cairn.service](deploy/cairn.service)) for
running without a container. Moving servers is a file copy: stop the old one, copy its newest backup **and
its `files/` directory** (attachments, which the backup doesn't hold) to the new one,
`cairn restore` the backup there, start. [docs/architecture.md](docs/architecture.md) maps the code;
[docs/api.md](docs/api.md) and [docs/mcp.md](docs/mcp.md) are for programs and models.

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

**Smoke:** `uv run python -m tests.browser.smoke [--shots DIR]` runs the design's acceptance path
(§5, steps 1–13), sorting a list (step 14), grouping one (step 15), opening subtasks in one
(step 16), the search palette (step 17), scrolling a list wider than its view (step 18), a
change morphed into the page (step 19), what a task waits on (step 20), milestones (step 21),
dragging a list's columns to the widths you want (step 22), long names in pills (step 23),
a project's board (step 24), a row dragged by touch (step 25) and a project's graph
(step 26) in headless Chromium on
127.0.0.1:8791–8806 and prints PASS or FAIL per step
(`uv run playwright install --only-shell chromium` once). The palette's step runs alone as
`uv run python -m tests.browser.palette [--shots DIR]`.

[AGENTS.md](AGENTS.md) holds the rules the code rests on and how changes are made;
[ROADMAP.md](ROADMAP.md) and [issues/](issues/) the work ahead.
[spec/spike-0.1.0/](spec/spike-0.1.0/) is the frozen record of how 0.1.0 was designed: the design
itself, and the two studies behind the pebble mark.

## The name

A cairn is a stack of stones that marks the trail for whoever comes next. Cairn's mark is three
of them, the capstone coral, or a site's own colour.

## License

Apache-2.0; see [LICENSE](LICENSE). Nunito, the wordmark's face, is under the SIL Open Font
License ([OFL.txt](src/cairn/web/static/fonts/OFL.txt)); htmx and SortableJS are MIT; idiomorph
0.8.0 is Zero-Clause BSD (0BSD), which asks for no notice to be kept.
