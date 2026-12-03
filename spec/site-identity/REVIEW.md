# REVIEW — Name and colour each Cairn site, so installed copies can be told apart

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 0e5c16f  ·  **Base:** main (eaa04c8)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3

**Foreman's rulings, given to the reviewer as settled (not drift, not findings):**

- R1 is read as written: the site name shows exactly as given, and Cairn adds nothing around it.
- The 72 committed icon files under `static/icons/<colour>/` are the chosen approach (no image
  library at runtime). The generator `bin/site-icons.py` is graded for correctness; the files were
  spot-checked (several colours' 192 px PNG and their SVG), not audited one by one.
- The edge case where renaming a site without recolouring leaves the old name on installed copies'
  offline page until the next deploy is accepted.
- `src/cairn/web/__init__.py` is on the high-blast-radius list; the review checked that its change
  is no more than two Jinja globals.

## Verification run

The reviewer's probes, logs and images are in the worktree's gitignored `.local/review1/`.

- `uv run ruff check . && uv run ruff format --check .` → all checks passed; 278 files formatted.
- `uv run pytest` → exit 0, no failures (`pytest.log`). The log has 4,971 progress marks
  (875 `.` and 4,096 `u`, the subtest passes), the full suite at its usual size. The reviewer's
  "651 passed" reads as the test count without subtests; the run itself was the whole suite.
- `bin/throwaway.sh sh .local/review1/run.sh` → four servers on ports 8961–8964 (unset;
  `Lab` + `teal`; both empty; `R&D Lab's` + `coral`), each probed by `probe.py` for the manifest,
  the `<title>` of sign-in, My Tasks, an htmx fragment, offline and a closed link, the Apple
  web-app title, the sidebar wordmark, the top bar, the head's icon links, `/sw.js`, and a 200 from
  every icon URL named; then `CAIRN_SITE_COLOUR=plum` and `=Teal` (`throwaway.log`).
- `icons_check.py` → teal, coral, butter, slate and sky: 192 px PNG, maskable 512, touch icon and
  SVG compared with the originals (`icons_check.log`, `icons_192.png`, `icons_192_zoom.png`).
- `git diff origin/main...HEAD -- . ':(exclude)spec/' ':(exclude)src/cairn/web/static/icons/' | grep -nE '^\+.*\b[RP][0-9]+\b'`
  → matches only the seed `issues/site-identity.md`; no spec ids in `src/`, `tests/` or `bin/`.
- The browser smoke was not run here; CI runs it.

## Requirement → evidence matrix

All rows verified by the blind reviewer, by executed probe.

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `config.site_name`; the `site_name` global; every page's `title` block, `head_meta.html`, `sidebar.html`; the manifest built by `manifest_for`; `layouts/app.html` top bar and `cairn.js` `nameView` | Throwaway servers: with `Lab`, manifest `name`/`short_name` `Lab`, titles "Sign in · Lab", "My Tasks · Lab", "Offline · Lab", "Link closed · Lab", fragment "My Tasks · Lab", Apple title and wordmark `Lab`, top bar "My Tasks"; unset and empty read exactly as base. `git grep` over `block title` / `<title`: every title uses `site_name` | ❌ F1 (top bar, names with `&`, `'`, `<`) |
| R2 | `assets.icons(colour)`, used by the head, `manifest_for` and `assets.shell`; `bin/site-icons.py`; `static/icons/<colour>/` | `teal` and `coral`: head links, manifest icons and the worker's shell all under `/static/icons/<colour>/`, every one 200; unset and empty keep `/static/icons/`. Spot check: only the capstone changed, alpha untouched, core pixels equal `--<name>-dot` (teal `#3fb5c0`), SVG `.cap` fills equal the dot, `.ico` keeps 16 and 32 px | ✅ |
| R3 | `config.py` validation | `CAIRN_SITE_COLOUR=plum` and `=Teal` → exit 2, `cairn: CAIRN_SITE_COLOUR must be one of sky, lilac, rose, peach, butter, mint, sage, teal, lavender, coral, sand, slate, not 'plum'` | ✅ |
| R4 | `README.md`, `docs/deploy.md` settings tables | Read: both list `CAIRN_SITE_NAME` (default `Cairn`, what it shows) and `CAIRN_SITE_COLOUR` (default unset, the twelve names, refuses to start otherwise) | ✅ |

Unmapped changes (possible scope creep): none. The sidebar's ellipsis CSS and the `nameView`
change serve R1; `AGENTS.md`, `docs/architecture.md`, `ROADMAP.md` and the seed follow
§ Conventions.

Also checked: `src/cairn/web/__init__.py` adds exactly two Jinja globals (`site_name`, `icons`) and
nothing else. `AGENTS.md` (coupled core, § Invariants 8, Commands) and `docs/architecture.md` are
updated for `shell()`, `icons()` and `bin/site-icons.py`; `git grep` finds no stale `SHELL` or
`MANIFEST` reference in them. The service worker still precaches only `assets.shell(…)` by
`VERSION`; a colour-only change alters `/sw.js`, so the worker reinstalls and fetches the new icons
(old entries linger unused, harmless; dropped).

## Findings

### F1 [LOW/CONFIRMED] The server-rendered top bar keeps the site name when it holds `&`, `'` or `<`
- **Where:** `src/cairn/web/templates/layouts/app.html:18`,
  `{{ self.title() | replace(" · " ~ site_name, "") }}`.
- **Failure scenario:** `CAIRN_SITE_NAME="R&D Lab's"` → the narrow screens' top bar reads
  "My Tasks · R&D Lab's", where R1 says it shows only the page's name. `self.title()` is already
  escaped (`R&amp;D Lab&#39;s`); the plain `" · " ~ site_name` it searches for is not, so nothing
  is removed. A name like "R&D" or "Ada's lab" is one an operator would type.
- **Evidence:** `throwaway.log`, port 8964: `[my-tasks] topbar: My Tasks · R&amp;D Lab&#39;s`;
  `Lab` on 8962 gives `topbar: My Tasks`. Reproduced in Jinja alone (`topbar_fix_sketch.log`).
- **Why LOW:** `cairn.js` `nameView` strips the name again on load from the decoded title and
  Apple meta, so the wrong text likely shows only before the deferred script runs or with
  JavaScript off. That correction was not observed (no browser in the review): PLAUSIBLE by
  construction, settled by a phone-width load.
- **Fix, checked in the same log:** escape the needle, `replace(" · " ~ site_name|e, "")`, which
  gives "My Tasks" for `Lab`, `Cairn`, `R&D Lab's` and `<b>x</b>`. Pin it with a test that renders
  the top bar for a name holding `&` and `'`; today's tests use only `Lab`, and `<b>Lab</b>` on
  `/login`, which has no top bar.
- **Touches:** R1.

No `DESIGN` finding: the icon folder is decided once, in `assets.icons(colour)`, and the head, the
manifest and the worker all call it.

**Seed citation (a build step, not a finding):** `issues/site-identity.md` still cites
`routes/system.py` → `MANIFEST`, which this diff replaced with `manifest_for`; re-anchor it before
landing.

## Human-gate triggers

- None. F1 cites `layouts/app.html`, which is not on § Invariants' high-blast-radius list, and
  violates no `[human gate]` section. The one high-blast-radius file the diff touches,
  `src/cairn/web/__init__.py`, carries no finding.

## Cycle 2 — foreman ruling and spot fix (2026-12-02)

F1 (LOW) took code-review Step 6's LOW-only spot-fix route on the foreman's ruling. R1
(`530137d`) escapes the name before stripping it from the title
(`replace(" · " ~ site_name | e, "")` in `layouts/app.html`), pinned by
`test_the_top_bar_drops_a_name_that_needs_escaping` (red on the reviewed commit, green after),
and re-anchors the seed's `MANIFEST` reference to `manifest_for`. Gate on that tree: ruff and the
format check clean; pytest 4,972 tests (subtests included), 0 failures. Verdict: approved.
