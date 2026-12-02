---
status: unshaped
kind: spike
appetite: big
lane: public
---

# A spike: `cairn` becomes the API client, and the server's tool becomes `cairn-server`

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The `cairn` command is the server's admin tool: it inits, serves, invites, resets and backs up,
and it runs where the database is. A person who wants to script their own work against a Cairn
server has only `curl` and `/api/v1` (the token exchange, then JSON by hand).

## Why it was deferred

The maintainer asked for it on 2026-12-02 as a spike, alongside `issues/cairn-tui.md`, and settled
the split the same day: "distinct entry points … `cairn-admin`, and then `cairn` for the api
tooling, then `cairn-tui` for the TUI." Then: "Or `cairn-server` might make more sense." The
server tool's name is open between the two; this seed uses `cairn-server`.

## Outcome / vision

Three entry points, one package family:

- **`cairn-server`** is today's `cairn` (init, serve, invite, reset, backup, restore, fixtures),
  renamed. It runs where the server's data is.
- **`cairn`** is the API client. A person stores a server URL and the key id and secret they
  minted in the web; it exchanges them for tokens as needed and offers what `/api/v1` does (list
  projects and tasks, create, update and complete tasks, set fields, comment, search). Output is
  readable by default and JSON on request, so it pipes into other tools.
- **`cairn-tui`** is the terminal app (`issues/cairn-tui.md`), on the same client.

## Sketch of the acceptance criteria

- **R1** — `cairn-server` SHALL do everything today's `cairn` does, with the same subcommands and
  options; the container image, `docs/deploy.md`, the README and `bin/throwaway.sh` SHALL name it.
- **R2** — `cairn` SHALL use a server and minted key kept in a per-user config, never in shell
  history, and SHALL refresh its token without asking.
- **R3** — Its commands SHALL cover the API's read and write operations, under the key's own
  rights, with errors as the API states them; every one SHALL offer JSON output and exit non-zero
  on an API error.
- **R4** — Installing the client alone SHALL NOT need the server's runtime set up (no database, no
  data directory).
- **R5** — The spike SHALL end with a report: coverage of `/api/v1`, gaps found, and the shape of
  the client library `cairn` and `cairn-tui` share.

## Notes

- **Name:** `cairn-server` or `cairn-admin`, to settle at shaping.
- **The rename is a breaking change for operators.** The deploy's start command, any scripts and
  muscle memory say `cairn serve`. Open for shaping: a release note and a version bump, and
  whether `cairn` keeps answering the old admin verbs with a pointer to `cairn-server` for one
  release.
- Open for shaping: one distribution with three scripts, or separate distributions (a client that
  installs without the server's dependencies); secret storage (a file with tight permissions, or
  the OS keyring). All three stay on CmdKit.
- Related: `issues/cairn-tui.md` builds on the same client.
- Spike conventions follow `spec/spike-0.1.0/`.
- Found by: the maintainer, 2026-12-02.
