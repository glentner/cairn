# GOAL — Name and colour each Cairn site, so installed copies can be told apart

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** site-identity
- **kind:** feature
- **appetite:** small · *two settings that flow to a handful of places: the manifest, the page
  head, the sidebar and the icons. The icon colour is the only part with design weight.*

## Problem

Someone who uses several Cairn sites (work, a conference, personal) and installs each as an app
gets several identical Dock or home-screen icons, each named "Cairn". The name is fixed in the
manifest (`routes/system.py` → `MANIFEST`), in every page's `<title>` (`base.html` and each page's
`title` block) and in the Apple web-app title (`components/head_meta.html`), and the icons are
fixed pre-rendered files under `static/icons/` with a coral capstone. Each site is already
isolated by its origin (its own cookies and storage); only telling them apart is missing.

## Outcome / vision

A site's operator sets a short name and a colour in the environment (or `cairn.toml`). The
installed app's name, the browser tab's title, the sidebar's header and the app icon carry them,
so a "Lab" site with a teal capstone and a "Conf" site with a lilac one are distinct at a glance in
the Dock, in Cmd-Tab, in a tab strip and on a phone's home screen. Unset, a site looks exactly as
today. The colour is one of the twelve Cairn already offers for projects and teams, so the icon
stays in Cairn's own palette and still reads as Cairn.

## Acceptance criteria (the contract)

- **R1** — WHEN `CAIRN_SITE_NAME` is set, the manifest's `name` and `short_name`, the Apple
  web-app title, and the sidebar's header SHALL show its value as given, and every page's
  `<title>` SHALL show it where it shows "Cairn" today (`My Tasks · Lab`). The narrow screens'
  top bar SHALL still show only the page's own name. WHEN it is unset or empty, all of these SHALL
  read as they do today.
- **R2** — WHEN `CAIRN_SITE_COLOUR` names one of the twelve colours of the project colour picker
  (`sky` … `slate`), the favicon, the Apple touch icon and every manifest icon, maskable included,
  SHALL draw the capstone in that colour, and the URLs pages and the manifest give for them SHALL
  differ from the unset site's. WHEN it is unset or empty, the icons and their URLs SHALL be
  today's.
- **R3** — IF `CAIRN_SITE_COLOUR` is set to anything that isn't one of those twelve names, THEN
  `cairn serve` SHALL refuse to start, exit non-zero and print a message that names the twelve
  choices.
- **R4** — The settings tables in `README.md` and `docs/deploy.md` SHALL list `CAIRN_SITE_NAME`
  and `CAIRN_SITE_COLOUR`, each with its default and what it changes.

## Non-goals (no-gos)

- A switcher between sites: seeded separately, unscheduled.
- Per-person names or colours, a logo or icon upload, arbitrary (hex) colours.
- The in-page cairn mark (the sidebar's logo, which already takes the colour of the project in
  view; empty states; the offline page's mark) keeps its colours. Only the app icons change.
- Prose that names the product ("Back to Cairn", "Cairn needs the network") stays "Cairn".
- Changing the name or colour without a restart: settings are read once at start, as all are.

## Clarifications

- The seed's example "plum" isn't one of Cairn's twelve colours; the Outcome's example uses
  `lilac`. No behaviour hangs on it (shaping, 2026-12-02).
- R1 shows the value **as given**: an operator who wants "Cairn · Lab" in the Dock sets that
  whole string, and one who sets "Lab" gets "Lab". Cairn composes nothing around it. This is the
  seed's own wording ("SHALL show it") read literally, taken by the shaper under the foreman's
  standing ruling on the shape gate and named in its report for the review gate to overturn
  (shaping, 2026-12-02).

## Related materials

- Seed: [`issues/site-identity.md`](../../issues/site-identity.md)
- `src/cairn/web/routes/system.py` (`MANIFEST`), `src/cairn/web/assets.py` (`ICONS`, `SHELL`),
  `src/cairn/web/templates/components/head_meta.html`, `src/cairn/web/templates/base.html`,
  `src/cairn/web/templates/layouts/app.html` (the top bar's title),
  `src/cairn/web/templates/components/sidebar.html`, `src/cairn/web/static/icons/`,
  `src/cairn/web/filters.py` (`COLOURS`), `src/cairn/config.py`
- `docs/deploy.md` → settings table; `README.md` → settings table
- `spec/spike-0.1.0/DESIGN.md` → B18 (installable)
