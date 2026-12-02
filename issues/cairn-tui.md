---
status: unshaped
kind: spike
appetite: big
lane: public
---

# A spike: `cairn-tui`, Cairn in the terminal with Textual

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Cairn's whole interface is the browser. People who live in a terminal, often over SSH, have no
way to work their tasks without leaving it.

## Why it was deferred

The maintainer asked for it on 2026-12-02 as a spike once the slated features are in place, so it
can aim at the whole interface, not a moving target.

## Outcome / vision

A `cairn-tui` command (one of three entry points, with `cairn-server` and `cairn`) opens a Textual
app that does as much of the web interface as a text interface can: the sidebar of projects, a
project's list (sort, groups, subtasks, columns), My Tasks, the task pane (fields, notes, comments,
history), search, and keyboard-first editing. It talks to a Cairn server through `/api/v1` with a
minted key, so it needs no access to the server's database. The spike's report says what translated
well, what didn't, and what a real cycle would take.

## Sketch of the acceptance criteria

- **R1** — `cairn-tui` SHALL sign in with a key id and secret minted in the web, and SHALL show
  exactly what `/api/v1` gives that person.
- **R2** — It SHALL cover, at least read-only: projects, a project's list, My Tasks, a task's
  detail and search; and SHALL edit what the API allows.
- **R3** — The spike SHALL end with a report: coverage against the web, gaps in `/api/v1` it found,
  and a recommended shape for a real cycle.

## Notes

- Open for shaping: one package or its own (`cairn-tui` as an extra of `cairn`, or a separate
  distribution). It uses the API client that `issues/cli-api-client.md` builds for `cairn`,
  so that client is shaped once.
- Spike conventions follow `spec/spike-0.1.0/`: time-boxed, report-first.
- Found by: the maintainer, 2026-12-02.
