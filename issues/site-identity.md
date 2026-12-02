---
status: adopted:site-identity
kind: feature
appetite: small
lane: public
---

# Name and colour each Cairn site, so installed copies can be told apart

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Someone who uses several Cairn sites (work, a conference, personal) and installs each as an app
gets several identical Dock or home-screen icons, each named "Cairn". The manifest's name is
fixed (`routes/system.py` → `MANIFEST`, now `manifest_for`), and so are the icons and the page title. Each site is
already isolated by its origin (its own cookies and storage); only telling them apart is missing.

## Outcome / vision

A site's operator sets a short name and a colour in the environment. The installed app's name, the
browser tab's title, the sidebar's header and the app icon carry them, so "Cairn · Lab" with a
teal capstone and "Cairn · Conf" with a plum one are distinct at a glance in the Dock, in Cmd-Tab
and on a phone. Unset, a site looks exactly as today.

## Sketch of the acceptance criteria

- **R1** — WHEN `CAIRN_SITE_NAME` is set, the manifest's `name` and `short_name`, every page's
  `<title>`, the Apple web-app title and the sidebar header SHALL show it; unset, they show
  "Cairn" as today.
- **R2** — WHEN `CAIRN_SITE_COLOUR` names one of Cairn's existing swatch colours, the app icons
  (favicon, touch icon, manifest icons, maskable included) SHALL use it for the capstone; unset,
  they are today's. An unknown name SHALL stop the server at start with a message listing the
  choices.
- **R3** — `docs/deploy.md`'s settings table SHALL list both.

## Notes

- Icons today are pre-rendered PNGs. Prefer variants rendered once (a script, committed) over
  any image library at runtime; or an SVG the server fills, where the platform accepts SVG.
  The plan decides by size and simplicity.
- Not in scope: a switcher between sites (seeded separately as unscheduled), per-person names,
  a logo upload.
- Asked for by the maintainer, 2026-12-02, before the first multi-site use.
