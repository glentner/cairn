---
status: unshaped
kind: feature
appetite: small
lane: public
---

# A menu of your other Cairn sites

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Someone on several Cairn sites (each its own origin, each its own installed app) has no way to
jump from one to another inside Cairn. Asana, Slack and Discord offer an account or workspace
switcher; they can because every workspace lives under one domain. Cairn is one server and one
SQLite file per site by design, so a single-window switcher would mean multi-tenancy.

## Why it was deferred

`site-identity` (#21) gave each site a name and a colour, so installed copies can be told apart,
and left a switcher out as a non-goal, to be seeded on its own (`spec/site-identity/GOAL.md`).
The maintainer asked for it on 2026-12-02 and wants to live with labelled icons first, so it is not scheduled (Part IV).

## Outcome / vision

The account menu lists the person's other sites by name, as links. Opening one goes to that
site, in its installed app if the platform routes it there, else in the browser.

## Notes

- First check how macOS (Safari "Add to Dock", Chrome) and iOS route a link to another origin
  from an installed web app; if it always lands in the browser, say so in the GOAL.
- Where the list lives (per person on each site, or entered once) is for shaping.
- Builds on `site-identity`'s names and colours (`spec/site-identity/`).
