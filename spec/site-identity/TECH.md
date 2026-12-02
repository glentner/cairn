---
slug: site-identity
title: Name and colour each Cairn site, so installed copies can be told apart
kind: feature
appetite: small
status: blocked
branch: feature/site-identity
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: A site's name, wherever Cairn names itself
  status: done
  satisfies:
  - R1
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke
- id: P2
  name: A site's colour in its icons, and the cycle's close
  status: done
  satisfies:
  - R2
  - R3
  - R4
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 0e5c16fec6e922cfdd9d737fc5dad4933b2aa84f
  verdict: changes-requested
  blocked_reason: 'F1 (LOW): top bar keeps an HTML-escaped site name'
  cycle: 1
---

# TECH.md — Name and colour each Cairn site, so installed copies can be told apart

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/site-identity/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  the suite time, and the checks for a human.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- The smoke runs last in each gate, alone, under the shared lock the build brief names; the
  steps before it run without the lock, on the same tree.

---

## Phase P1 — A site's name, wherever Cairn names itself
**Satisfies:** R1, R4 (its `CAIRN_SITE_NAME` half) · **Depends on:** —
**Goal:** `CAIRN_SITE_NAME` set shows in the manifest, the Apple title, every page title and the
sidebar, the top bar still shows the page's own name, and the unset site renders as today.

- [x] Tests first, red on the base for the reason PLAN § 6 gives, in a new
  `tests/test_site_identity.py`: the settings parse (name unset, set, empty); with
  `site_name="Lab"`, the manifest's `name` and `short_name`, `My Tasks · Lab` as the page title
  on a direct load and in a swap's `<title>`, the Apple title, the sidebar's wordmark and
  `aria-label`, and the top bar showing `My Tasks` alone.
- [x] `src/cairn/config.py`: `DEFAULTS["site"]` with `name` and `colour` (both `""`);
  `Settings.site_name` (default `"Cairn"`), set from the stripped value or `"Cairn"`.
- [x] `src/cairn/web/__init__.py`: the `site_name` Jinja global (PLAN § 2, "The name").
- [x] Templates: `base.html`, `layouts/fragment.html`, the fourteen pages' title blocks and
  `offline.html` use `site_name`; `layouts/app.html`'s strip and `cairn.js` `nameView()` strip
  the site's name (read from the `apple-mobile-web-app-title` meta); `head_meta.html`'s Apple
  title; `sidebar.html`'s wordmark and `aria-label` (deviation row 1).
- [x] `cairn.css`: a long name in the sidebar's wordmark ends in an ellipsis.
- [x] `routes/system.py`: `manifest(config)` in place of `MANIFEST`, the route taking `config`.
- [x] `README.md` and `docs/deploy.md`: a `CAIRN_SITE_NAME` row in each settings table, with its
  default (`Cairn`) and what it changes.
- [x] The goldens stand unchanged (`tests/test_row_html.py` green without a rewrite).
- **Build note:** red on the base first: the new tests failed on `Settings` having no
  `site_name` (`.local/`, not committed). The manifest's builder is named `manifest_for(config)`,
  since the route keeps the name `manifest`; it takes the `Config` dependency like other routes.
  Mutants killed and restored: the top bar's strip put back to `" · Cairn"`, and `site_name`
  pinned to `"Cairn"`. A throwaway server with a 34-character name showed the sidebar's wordmark
  ending in an ellipsis at 1280 and 390 px, the close button in place, and the top bar naming the
  view alone after a swap. Gate: lint and format clean; the suite 4966 tests, 0 failed, 154.9 s;
  the smoke, under the shared lock, all 17 steps passed. The goldens stand unrewritten.
- **Verify:** the frontmatter's `verify:` (lint, format, the suite, the smoke last).
- **Touches:** `src/cairn/config.py`, `src/cairn/web/__init__.py`, `src/cairn/web/routes/system.py`,
  `src/cairn/web/templates/` (the files above), `src/cairn/web/static/js/cairn.js`,
  `src/cairn/web/static/css/cairn.css`, `tests/test_site_identity.py`, `README.md`,
  `docs/deploy.md`.

## Phase P2 — A site's colour in its icons, and the cycle's close
**Satisfies:** R2, R3, R4 (its `CAIRN_SITE_COLOUR` half) · **Depends on:** P1
**Goal:** `CAIRN_SITE_COLOUR` picks a copy of the icons with the capstone in that colour, at its
own URLs, everywhere the icons are named; an unknown colour stops `cairn serve`.

- [x] Tests first, red on the base, in `tests/test_site_identity.py`: an unknown colour raises
  `ConfigError` naming all twelve; `python -m cairn serve --port 8961` with
  `CAIRN_SITE_COLOUR=plum` exits 2 within a timeout, its stderr naming the twelve; with
  `site_colour="teal"` the head's three icon links, the manifest's three icons and `/sw.js`'s
  shell start `/static/icons/teal/` and each loads (PNG sizes, ICO magic, the SVG's cap fill);
  the directories under `static/icons/` are exactly `COLOURS`, each with the six files.
- [x] `bin/site-icons.py` (PEP 723, Pillow pinned exactly), the method of
  [research/02](research/02-icon-variants.md); run it and commit its 72 files. Record the total
  bytes in this phase's build note.
- [x] `src/cairn/config.py`: `Settings.site_colour` and the check against `COLOURS`
  (deviation row 2).
- [x] `src/cairn/web/assets.py`: `ICONS` as names, `icons(colour)`, `shell(colour)`, the
  docstring; `src/cairn/web/__init__.py`: the `icons` global; `head_meta.html`'s icon links;
  `manifest(config)`'s icons; `/sw.js` with `assets.shell(config.site_colour)`;
  `tests/test_pwa.py` reads `assets.shell("")` where it read `assets.SHELL`.
- [x] `AGENTS.md` (§ Factory's coupled-core row, § Invariants § 8) and `docs/architecture.md`
  (the worker line, the `icons/` line and the script): `assets.shell(…)` for `assets.SHELL`.
- [x] `README.md` and `docs/deploy.md`: a `CAIRN_SITE_COLOUR` row in each settings table, naming
  the twelve choices and that an unknown one stops the server.
- [x] **Standing: the deferral ledger.** Walk every phase body above and every build amendment for
  "do not fix here", "known limitation", "left as a follow-up", "deferred" and "seed" in prose and
  list items (never headings, never the factory's own amendment or triage lines); each such item
  has an `issues/<slug>.md` (from the `ISSUE.md` template, `status: unshaped`, `lane: public`)
  and a `ROADMAP.md` entry pointing at it. The plan filed none.
- [x] **Standing: suite time.** Report the suite's time and the smoke's against `main`, back to
  back on one host, in this phase's record.
- [x] **For a human (no gate can see these):** the coloured icon installed with Safari's "Add to
  Dock" and Chrome's install on macOS (the Dock and Cmd-Tab), and with "Add to Home Screen" on
  iOS; the favicon in a tab strip in light and dark; a long site name in the sidebar on a wide
  screen and in the drawer on a phone.
- **Build note:** red on the P1 tree first: no `site_colour`, no refusal, `cairn serve` with
  `plum` still serving at the timeout, no `icons/<colour>/` directories (`.local/`, not
  committed). `bin/site-icons.py` pins `pillow==13.0.0`; it recolours each of the ICO's two
  sizes as drawn rather than scaling one. Its 72 files total **567,396 bytes** (the plan's lab
  measured 573,024 with the ICO's 16 px scaled from its 32); a second run wrote identical bytes.
  The settings check is a small `site_colour(name)` function in `cairn.config` beside
  `parse_size`, with the deferred import of deviation row 2. A throwaway drive of
  `CAIRN_SITE_COLOUR=plum cairn serve` printed `cairn: CAIRN_SITE_COLOUR must be one of sky, …,
  slate, not 'plum'` and exited 2. Mutants killed and restored: the colour check disabled (the
  refusal and `cairn serve` tests red), and `icons()` always today's directory (the icons test
  red). Gate: lint and format clean; the suite 4971 tests, 0 failed, 147.5 s; the smoke under
  the shared lock, all 17 steps passed. Production lines against `eaa04c8`: `src/` +121 / −76
  (templates and the manifest's re-indent are most of both columns), `bin/site-icons.py` +94.
  The ledger walked both phase bodies, the plan and the branch's commit bodies: nothing was
  deferred, so no issue is filed. Suite time, back to back on one host (load about 3,
  2026-12-02): this branch 4971 tests in 147.5 s; `main` (`eaa04c8`) 4961 in 155.7 s. The
  smoke under the lock: this branch 17 steps in 184 s; `main` 17 in 186 s. The checks for a
  human above stand as written; no gate saw them.
- **Verify:** the frontmatter's `verify:` (lint, format, the suite, the smoke last).
- **Touches:** `bin/site-icons.py`, `src/cairn/web/static/icons/<colour>/` (72 files),
  `src/cairn/config.py`, `src/cairn/web/assets.py`, `src/cairn/web/__init__.py`,
  `src/cairn/web/routes/system.py`, `src/cairn/web/templates/components/head_meta.html`,
  `tests/test_site_identity.py`, `tests/test_pwa.py`, `AGENTS.md`, `docs/architecture.md`,
  `README.md`, `docs/deploy.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
