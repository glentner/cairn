---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A long team name on a person's page is cut off with no ellipsis

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A person's page lists their teams as chips in each team's colour
(`src/cairn/web/templates/people/person.html`, the `.chip` links under "Teams"). A `.chip` is a
flex box (`src/cairn/web/static/css/cairn.css`, `.chip`) that asks for `text-overflow: ellipsis`,
which a flex box passes by, so a team name longer than the page's width (up to 80 characters) is
likely cut mid-letter, with no `title` to show the rest. Not yet checked on screen. Pre-existing
on `main`.

## Why it was deferred

Found by `team-pill-ellipsis`' adversarial plan review: the chip isn't a `.pill`, so it is outside
that cycle's contract (a pill too long for its place ends in an ellipsis).

## Outcome / vision

A team's chip on a person's page ends a long name in an ellipsis inside its colour, at desktop
and phone widths, and its full name is a hover or a tap (the team's page) away.

## Sketch of the acceptance criteria

- **R1** — WHEN a person is on a team whose name is longer than the chip's room, the chip SHALL
  end the name in an ellipsis inside its colour, at desktop and phone widths.
- **R2** — Shaping decides whether other `.chip`s (a task's projects in the pane) are covered.

## Notes

- Likely fix: the same construction `team-pill-ellipsis` gave the editors list's team pill, a
  name span that ends in an ellipsis inside the flex chip, plus a `title`.
- `team-pill-ellipsis`' probe (`spec/team-pill-ellipsis/verify/pill_probe.py`) can add the page.
