# PLAN — Name and colour each Cairn site, so installed copies can be told apart

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

Two settings, `site.name` and `site.colour`, join `cairn.config`. The name takes the place of the
literal "Cairn" wherever the app names itself: the manifest, the Apple title, every page title
(and the two places that strip the title's suffix for the top bar), and the sidebar's wordmark.
The colour picks a directory of icons: today's `static/icons/`, or `static/icons/<colour>/`, a
copy of today's set with the capstone recoloured to that colour's dot, drawn once by a committed
script (`bin/site-icons.py`, Pillow as an inline dependency, never a runtime one) and committed:
72 files, 573,024 bytes for all twelve. Pages, the manifest and the service worker's shell read
that one directory. Two phases, the name and then the colour.

## 2. Design

### Settings (R1, R3) — `src/cairn/config.py`

- `DEFAULTS["site"] = {"name": "", "colour": ""}`, so `CAIRN_SITE_NAME`, `CAIRN_SITE_COLOUR` and
  `cairn.toml`'s `[site]` all reach them.
- `Settings` gains `site_name: str = "Cairn"` and `site_colour: str = ""`, after `max_upload`.
  `build()` sets `site_name` to the value stripped, or `"Cairn"` when that is empty; and
  `site_colour` to the value stripped (exact names, as the colour picker's).
- A set colour that isn't in `cairn.web.filters.COLOURS` raises
  `ConfigError("CAIRN_SITE_COLOUR must be one of sky, lilac, …, slate, not 'plum'")`, which the
  CLI prints as `cairn: …` with exit 2 before `cairn serve` binds. `COLOURS` is imported inside
  that check, because `cairn.web` imports `cairn.config` at package import (deviation row 2).

### The name (R1)

- `src/cairn/web/__init__.py` → `configure_jinja`: the globals gain `site_name=config.site_name`.
- `<title>`: `base.html` and `layouts/fragment.html` default to `{{ site_name }}`; the fifteen
  page templates' `… · Cairn` become `… · {{ site_name }}` (the fourteen pages and
  `offline.html`).
- The top bar: `layouts/app.html` strips `" · " ~ site_name` instead of `" · Cairn"`;
  `cairn.js` `nameView()` strips `" · " + <the site's name>` from the end of `document.title`,
  reading the name from the `apple-mobile-web-app-title` meta the page already carries, so the
  rule has one source on the page and the goldens' markup doesn't move.
- `components/head_meta.html`: `apple-mobile-web-app-title` is `{{ site_name }}`.
- `components/sidebar.html`: the wordmark shows `site_name`, except the product's own name, which
  stays the lowercase `cairn` wordmark (deviation row 1); the link's `aria-label` is
  `"{{ site_name }}, My Tasks"`. `cairn.css` lets a long name end in an ellipsis inside the
  sidebar's top row (`min-width: 0`, `overflow: hidden`, `text-overflow: ellipsis`,
  `white-space: nowrap` on the brand's wordmark), so the close button keeps its place.
- `routes/system.py`: `MANIFEST` becomes `manifest(config)`, a function of the settings: the same
  dict with `name` and `short_name` from `config.site_name` (and, in P2, its icons from the
  site's directory). The route takes `config` as a dependency.
- Prose that names the product ("Back to Cairn") and the MCP server's name stay (GOAL non-goals).
  The sign-in card (`layouts/bare.html`) keeps the `cairn` wordmark: the GOAL names the sidebar,
  and the card's page title already carries the site's name.

### The colour (R2, R3)

- `bin/site-icons.py`, a script with PEP 723 metadata (`dependencies = ["pillow==<pinned>"]`),
  run as `uv run bin/site-icons.py` from the repo root. It reads today's six icons from
  `src/cairn/web/static/icons/` and the twelve `--<name>-dot` values from `cairn.css`, and writes
  `static/icons/<name>/` for each: the four PNGs and the ICO recoloured by the method in
  [research/02](research/02-icon-variants.md) (only inside the capstone's box, an edge pixel's
  share of the capstone kept, alpha kept, the ICO at 16 and 32), and `favicon.svg` with both
  `.cap` fills set to the dot. Its output is committed; the app never runs it.
- `src/cairn/web/assets.py`: `ICONS` becomes the six file names; `icons(colour)` returns where a
  site's icons are, `"/static/icons/"` or `f"/static/icons/{colour}/"`; `SHELL` becomes
  `shell(colour)`, today's list with the icons from `icons(colour)`. The module's docstring says
  so. `VERSION` already hashes everything under `static/`.
- `configure_jinja`: the globals gain `icons=assets.icons(config.site_colour)`;
  `head_meta.html`'s three icon links write `{{ icons }}favicon.ico` and so on.
- `manifest(config)`: its three icons' `src` start with `assets.icons(config.site_colour)`.
- `/sw.js`: `shell=assets.shell(config.site_colour)`. The cache's name stays
  `cairn-shell-{VERSION}`: a new colour changes the worker's text, so the browser installs it and
  its install refetches the whole shell.
- The unset site's icon URLs and files are today's, so `tests/test_polish.py`,
  `tests/test_pwa.py` and the goldens stand as they are.
- `AGENTS.md` (§ Factory's coupled core, § Invariants § 8) and `docs/architecture.md` say
  `assets.shell(…)` where they say `assets.SHELL`; `docs/architecture.md`'s `icons/` line names
  the per-colour copies and the script that draws them.

### Docs (R4)

`README.md` and `docs/deploy.md`'s settings tables gain `CAIRN_SITE_NAME` (P1) and
`CAIRN_SITE_COLOUR` (P2), each in the commit that adds the setting (§ Conventions).

### Design fit

- **Seam:** `cairn.config.Settings` and `configure_jinja`'s globals, which already carry settings
  into templates; the existing static router and `assets`' icon list.
- **Adds:** a site has a name and an icon directory; both are fixed at start like every setting.
- **Cost:** about +45 / −20 production lines in `src/` (config ~12, assets ~8, system ~8, globals
  2, CSS ~4, templates ~22 changed in place, `cairn.js` ~3), plus `bin/site-icons.py` (~55) and
  72 generated files (573,024 bytes). Tests and docs apart.
- **Case analyses:** one branch grown: the sidebar's wordmark is `cairn` for the product's name
  and the name as given otherwise (deviation row 1). The title suffix is still stripped in two
  places (the top bar's first render and `nameView()` after a swap), as today; only the literal
  becomes the site's name.
- **Deleted:** no special case; the constants `MANIFEST` and `SHELL` become functions of the
  settings (`manifest(config)`, `shell(colour)`), and the hard-coded `"Cairn"` in the two title
  strips becomes the site's name.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `Settings.site_name`; the `site_name` global; `<title>` in `base.html`, `fragment.html`, fifteen templates; `head_meta.html`'s Apple title; `manifest(config)`'s `name` and `short_name`; the sidebar's wordmark; the top bar strip in `app.html` and `nameView()` |
| R2 | `bin/site-icons.py` and `static/icons/<colour>/`; `assets.icons(colour)` and `shell(colour)`; the `icons` global in `head_meta.html`; `manifest(config)`'s icons; `/sw.js`'s shell |
| R3 | `Settings.build`'s check against `COLOURS`, raising `ConfigError` (exit 2, the twelve names) |
| R4 | `README.md` and `docs/deploy.md` settings tables |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research and again on this design.

- **High-blast-radius paths:** `src/cairn/web/__init__.py` is touched, two Jinja globals only
  ([research/01](research/01-app-factory.md)); trigger 2 fired and the planner did the reads
  itself (small appetite, one file's contract). No other listed path is touched.
- **§ 4 Auth** — `build_auth`, CSRF, cookies and the exception handlers are unchanged; the
  manifest, `/sw.js` and `/static` stay public as today, and a colour's icons are static files
  under the same router.
- **§ 8 The interface** — every URL still loads by itself (titles and the top bar are rendered on
  a direct load and on a swap alike). The service worker still precaches only the shell (now
  `assets.shell(colour)`) by `assets.VERSION`, never a page; § 8's wording and the profile's
  coupled-core row are updated in the same commit (§ Conventions). The sidebar's top row keeps
  its 44 px close button: a long name ends in an ellipsis. Nothing is loaded from a CDN; Pillow
  is not a dependency of the app (the script's inline metadata pins it).
- **§ 9 Tests** — made-up names only ("Lab", "Conf"); the one test that runs `cairn serve` fails
  before binding, and binds 127.0.0.1 on port 8961 if a regression lets it start; goldens stand
  (the unset site renders as today).
- **§ Conventions** — a setting updates `README.md` and `docs/deploy.md` in the same commit; the
  script's dependency is pinned exactly; no spec ids in `src/` or `tests/`; public repo: example
  names only.
- § 1–3, 5–7 are not touched.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. The sidebar's wordmark branches: `cairn` for the product's name, the site's name otherwise. | The unset site must look as today, where the wordmark is the lowercase brand word; R1 says a set name shows as given. | Always `site_name` with CSS `text-transform: lowercase`: one rule, but "Lab" would read "lab", not as given. |
| 2. `Settings.build` imports `COLOURS` inside the colour check. | `cairn.web/__init__.py` imports `cairn.config`, so a top-level import of `cairn.web.filters` from `cairn.config` cycles. | Moving `COLOURS` to a new leaf module: one more module and four imports moved for one membership check. |

## 4. Rabbit holes (resolved)

- **Drawing coloured PNGs without a runtime image library, and without changing the unset
  site's icons** → recolour today's files with a committed script; checked on all twelve, edges
  clean, 573,024 bytes ([research/02](research/02-icon-variants.md)).
- **What `web/__init__.py` exposes and where "Cairn" is written** → two globals; the full list of
  sites ([research/01](research/01-app-factory.md)).
- **The import cycle for `COLOURS`** → import inside the check (row 2).
- **Adversarial design review:** not run. Trigger 3 doesn't fire (no gate, assertion or harness
  is a deliverable), and the lean path runs no fan-out.

## 5. Risks & open questions

- **A renamed site's offline page.** The worker refetches its shell (the offline page included)
  when its text changes: a deploy, or a new colour. A rename alone leaves installed copies showing
  the old name on the offline page until the next deploy. Accepted: renames are rare, the page
  is shown only with the network gone, and versioning the cache by name adds a concept for it.
- **The recolour reads today's pixels.** If the icons are ever redrawn, the script is run again;
  its box and blend assume one saturated capstone apart from the other stones, as the set has
  today. The test below checks every colour's files exist and are the right sizes, not their
  pixels; their look is a human's check (§ 6).
- **Platforms cache icons hard.** Safari's "Add to Dock" and iOS take the icon when the app is
  added; a colour set after that shows only on a fresh add. The distinct URL keeps a fresh add
  from reusing the old file.

## 6. Verification strategy

`tests/test_site_identity.py`, proportionate:

- **Settings parse:** unset → `"Cairn"` and `""`; set → stripped values; empty → unset; an
  unknown colour → `ConfigError` naming all twelve.
- **`cairn serve` refuses an unknown colour:** `python -m cairn serve --port 8961` with
  `CAIRN_SITE_COLOUR=plum` (and a temporary `CAIRN_DATA`, `CAIRN_MODE=development`) exits 2
  within a timeout and its stderr names the twelve. On the base it starts serving and times out.
- **The name shows:** an app built with `site_name="Lab"`: the manifest's `name` and
  `short_name`, a page's `<title>` (`My Tasks · Lab`), the Apple title, the sidebar's wordmark,
  and the top bar showing `My Tasks` alone; a swap's `<title>` too.
- **The colour shows:** with `site_colour="teal"`: the head's three icon links, the manifest's
  three icons and `/sw.js`'s shell all start `/static/icons/teal/`, and each URL loads (PNG sizes
  as today's, the ICO's magic, the SVG's cap fill is teal's dot); the unset app's are
  `/static/icons/…` (already pinned by `test_polish.py` and `test_pwa.py`).
- **Every colour has its icons:** the directories under `static/icons/` are exactly `COLOURS`,
  each with the six files.

Each phase's gate is the profile's `verify` (lint, format, the suite, the smoke), with the
smoke run under the foreman's shared lock as the build brief says.

**What no gate can see (a human checks, in P2):** the coloured icons as installed: Safari's "Add
to Dock" and Chrome's install on macOS (Dock, Cmd-Tab), and "Add to Home Screen" on iOS; the
favicon in a tab strip in both schemes; a long site name in the sidebar on a wide screen and in
the drawer on a phone.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
