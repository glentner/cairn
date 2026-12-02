---
status: adopted:search-palette
kind: feature
appetite: big
lane: public
---

# A search palette, and a page for each person

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The `search` cycle gives Cairn a search over tasks, projects, people, teams and comments, but
only through `/api/v1` and the MCP. A person in the browser still finds a task by knowing its
project and scrolling. The maintainer's scope of 2026-12-01 asks for one "search everything" box,
opened with Cmd+K (Ctrl+K) from anywhere and from a visible control on the phone, that goes to
what it finds. A person result has nowhere to go: Cairn has no page for a person today. People
appear only in pickers, on team pages and in `/admin/people`.

## Why it was deferred

Split from `spec/search/` at its gate (2026-12-01, Q1): eighteen criteria and two deliverables
were over the size breaker. The search, its route and its tool land first, so the palette builds
on a result shape review has already graded. Nothing here is pre-existing debt; it is the second
half of a new feature.

## Outcome / vision

Anyone signed in presses Cmd+K, or taps the search control on the phone, types a few letters of
whatever they remember, and is one Enter or tap away from the task, project, person, team or
comment they meant. It feels like the rest of Cairn: soft, quick, and never surprising. The
palette shows exactly what `/api/v1` answers for that person, so it can never show more than
they could already find.

## Sketch of the acceptance criteria

Shaped as R12–R18 of `spec/search/GOAL.md` and moved here at its gate, renumbered. To be firmed
up at promotion.

- **R1** — WHEN a signed-in person presses Cmd+K on macOS, or Ctrl+K elsewhere, on any page,
  even while typing in a field, Cairn SHALL open the search palette with its box focused. WHEN
  they press Esc or the chord again, it SHALL close, change nothing, and give focus back where it
  was. WHILE it is open, the list's keys SHALL NOT act on the list behind it.
- **R2** — Every signed-in page SHALL show a search control, at every width and without opening
  the drawer, that opens the palette by click or tap. At a phone viewport (393 × 852, touch on)
  the palette SHALL fill the screen, and the on-screen keyboard SHALL NOT cover the results.
- **R3** — WHILE the person types, the palette SHALL show the results `/api/v1` gives that person
  for the box's text (up to five of a kind), in the same order, under a heading per kind. Each
  result SHALL show its title or name with the matching words marked, and its context: a task's
  visible homes and completed state, a comment's task and author, a person's username, a
  project's archived or private mark. A group with more SHALL offer the rest of its kind, and a
  query that finds nothing SHALL get a friendly line.
- **R4** — The first result SHALL be highlighted. Up and Down SHALL move the highlight through
  every group in order, and Enter, a click or a tap SHALL open the highlighted result. A screen
  reader SHALL announce the box as a combobox and each result as the highlight reaches it.
- **R5** — Opening a result SHALL go where its link goes and push the URL: a task as `/t/<id>`
  opens it; a comment as its task, scrolled to that comment and marked; a project at
  `/p/<id>`; a team at `/teams/<id>`; a person at their page (R6).
- **R6** — A person's page SHALL show their display name, username and teams, and the open tasks
  assigned to them that the viewer can see, each opening in the pane as on a team's page; their
  email only to an admin. A disabled or unknown person's page SHALL answer 404.
- **R7** — WHILE the box is empty, the palette SHALL show a short line saying what it searches
  and the shortcut, and no results.

## Notes

- Ruled at `spec/search/`'s gate (2026-12-01), carried here:
  - **Q8 (a):** a person result opens a new person page, modelled on a team's page
    (`/teams/<id>`: its members and the open tasks the viewer can see). Not taken: narrowing the
    palette to that person's tasks; people only through the API and the MCP.
  - **Q9 (a):** the empty palette shows a hint line only. Recent items and quick actions are
    deferred to their own seed. Not taken: recently opened items kept in the browser; quick
    actions in the empty box.
- Builds on `spec/search/` (R10's `GET /api/v1/search`, its grouped answer and plain-text
  excerpts). R3 holds the palette to the same answers.
- The list's keys (`j`, `k`, `x`, `n`, Enter) ignore any chord with Cmd, Ctrl or Alt held and
  stand down while a dialog is open (`static/js/cairn.js`, `KEYS`), so Cmd/Ctrl+K doesn't compete
  with them. `issues/keyboard-shortcuts.md` is separate.
- The person page is a list page: it settles editing rights before rendering, as the others do
  (`AGENTS.md` § Invariants § 2). New static files join `assets.SHELL` and move
  `assets.VERSION` (§ 8).
- Found by: `search` shape, split at its gate (2026-12-01)
