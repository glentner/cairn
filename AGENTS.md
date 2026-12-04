# AGENTS.md

Guidance for agents (and people) working **on** this repository. `CLAUDE.md` is a symlink to this
file. `README.md` is the user's view; `docs/architecture.md` is the map of the code and its
conventions; § Invariants below are the rules the design rests on; `ROADMAP.md` and `issues/` are
the work ahead; `spec/spike-0.1.0/` is the frozen record of how 0.1.0 was built and why (the design,
and the two identity studies). When this file and the code disagree, the code is ground truth: fix
this file.

## What this is

Cairn is a soft, self-hosted project tracker for small teams: Litestar and htmx over one SQLite
file, served by one Python process. `docs/architecture.md` maps `src/cairn/` module by module; read
it before changing anything structural. `docs/api.md` is the JSON API under `/api/v1`, `docs/mcp.md`
the MCP at `/mcp`, `docs/deploy.md` the container, the example systemd unit
(`deploy/cairn.service`) and their operation.

One process is the design, not a limit to grow out of: the writer lock, the in-memory rate limits
and the backup scheduler all assume exactly one worker on one host.

## Commands

```sh
uv sync --locked                                        # setup
uv run ruff check . && uv run ruff format --check .     # lint
uv run pytest                                           # the suite (~3½ min)
uv run pytest --shard 2/4                               # one of CI's four shards of it
uv run python -m tests.shards                           # check CI's shards run every test once
CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py # rewrite the goldens (§ Invariants 9)
uv run playwright install --only-shell chromium         # once, for the smoke
uv run playwright install webkit                        # once, for the smoke in WebKit
uv run python -m tests.browser.smoke [--shots DIR]      # every step in headless Chromium
uv run python -m tests.browser.smoke --engine webkit     # every step in WebKit, Safari's engine
uv run python -m tests.browser.step10 [--shots DIR]     # §5 step 10 alone, at a phone viewport
uv run python -m tests.browser.sorting [--shots DIR]    # step 14 alone, sorting a list
uv run python -m tests.browser.grouping [--shots DIR]   # step 15 alone, grouping a list
uv run python -m tests.browser.subtasks [--shots DIR]   # step 16 alone, subtasks in a list
uv run python -m tests.browser.palette [--shots DIR]    # the search palette's step alone
uv run python -m tests.browser.columns [--shots DIR]    # step 18 alone, a list wider than its view
uv run python -m tests.browser.redraw                   # step 19 alone, a change morphed into the page
uv run python -m tests.browser.dependencies [--shots DIR]  # step 20 alone, what a task waits on
uv run python -m tests.browser.milestones [--shots DIR]    # step 21 alone, milestones
uv run python -m tests.browser.widths [--shots DIR]     # step 22 alone, a list's column widths
uv run python -m tests.browser.pills [--shots DIR]      # step 23 alone, long names in pills
uv run python -m tests.browser.board [--shots DIR]      # step 24 alone, a project's board
uv run python -m tests.browser.touch [--shots DIR]      # step 25 alone, a row dragged by touch
uv run python -m tests.browser.graph [--shots DIR]      # step 26 alone, a project's graph
uv run python -m tests.bench.search                     # search's timings at full size (< 200 ms)
uv run python -m tests.bench.redraw [--browser PORT]    # a tick's cost at 300 rows, raw and gzipped
bin/throwaway.sh <cmd…>                                 # <cmd…> against a disposable Cairn
uv run bin/site-icons.py                                # redraw icons/<colour>/ after an icon changes
CAIRN_MODE=development CAIRN_DATA=./data uv run cairn serve   # a dev server on 127.0.0.1:8000
```

The smoke binds 127.0.0.1:8791–8806. A step run alone takes its engine from
`CAIRN_SMOKE_ENGINE` (`chromium`, the default, or `webkit`); `tests/browser/engine.py` lists
every check WebKit makes differently, and the smoke fails when a run's differences aren't those.
`cairn fixtures` fills a development database with a made-up committee.

## Factory

This repo is built by the spec-driven factory: GOAL → PLAN/TECH → build → blind review → publish.
The method and the skills live in the operator's KB (`method/agentic-engineering.md`,
`skill/code-*.md`). The cycle's records live here: `spec/{slug}/` for work in flight, `issues/` and
`ROADMAP.md` for deferred work. Inside this repo, its own rules win.

### Profile

| Key | Value |
|---|---|
| base | `main`, the branch every cycle starts from and lands on |
| branches | `feature/{slug}`, `fix/{slug}`: the prefix per GOAL `kind`; the set is open |
| commit categories | `[feature]`, `[fix]`, `[perf]`, `[refactor]`, `[docs]`, `[test]`, `[ci]`, `[design]`, `[deps]`, `[release]`, and new lowercase categories where one fits. Branch commits take the GOAL's `kind` verbatim (an open set); landing subjects use these categories |
| branch commits | `[{kind}] Build {slug} P<n>`, a body that says why; signed; no `Co-Authored-By` or other trailers |
| landing | `squash-pr`: one PR per cycle into `main`, squashed on merge, subject `[category] Imperative summary` |
| ci | `gh pr checks` must be green before landing: the `CI` workflow's *Lint*, *Tests (1/4)* to *Tests (4/4)*, *Browser smoke (§5)*, *Browser smoke (§5), WebKit, steps 1-17* and *…, steps 18-26* (the WebKit smoke in two halves) and *Container image* jobs |
| ci envelope | every CI run under 15 minutes of wall time (each job's `timeout-minutes: 15`; jobs run in parallel). The long pole is *Browser smoke (§5)*, about 9½–10 minutes on a runner (2026-12-03/04); a cycle that adds to the smoke measures its wall time before and after |
| setup | `uv sync --locked` |
| verify | `uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && uv run python -m tests.browser.smoke --engine webkit`. Red is a non-zero exit from any of the five; ruff findings are red, pytest warnings are not. No baseline file |
| throwaway environment | `bin/throwaway.sh <cmd…>` (contract below) |
| coupled core | `src/cairn/db/visibility.py` with `src/cairn/db/editing.py` and the templates' `can_edit(…)` calls; `src/cairn/web/api/` with `src/cairn/web/mcp.py`, `docs/api.md` and `docs/mcp.md`; `src/cairn/db/migrations/` with the `src/cairn/db/` modules that read the columns a migration adds; `src/cairn/web/static/` with `src/cairn/web/assets.py` (`shell()`, `icons()`, `VERSION`) and the service worker (`/sw.js` in `routes/system.py`) |
| same-commit rules | see § Conventions |
| high-blast-radius paths | see § Invariants |
| security lane | on: undisclosed security findings go to gitignored `.security/`, never `issues/` |
| release | see Release recipe (`release.trigger`) |

- `push`: by PR into `main`; no freeze window. **A merge to `main` is a deploy:** the maintainer's
  server builds and runs `main` on every push. Merges are the maintainer's.
- `build environment`: Python 3.14 (`.python-version`) through uv; Playwright's Chromium headless
  shell and its WebKit for the smoke (`uv run playwright install --only-shell chromium`, `uv run
  playwright install webkit`). The container image is
  built only in CI: the machine Cairn is developed on has no Docker.
- `scratch`: `.local/` (gitignored), for logs, probes and screenshots a resumable step depends on.

### Release recipe

```yaml
release:
  trigger: on-demand
  version:
    source: pyproject.toml project.version
    scheme: semver
    tag_format: "{v}"
    prerelease_syntax: '^\d+\.\d+\.\d+-(alpha|beta|rc)\.\d+$'
    propose_next: by-kind
  bump:
    lock: uv lock
    lockstep: []
    files: [pyproject.toml, src/cairn/__init__.py, uv.lock]
    diff_rule: only the version string in pyproject.toml and src/cairn/__init__.py, and the lockfile's own entry for cairn
    subject: "[release] Version {v}"
  gate:
    - uv sync --locked
    - uv run ruff check .
    - uv run ruff format --check .
    - uv run pytest
    - uv run python -m tests.shards
    - uv run python -m tests.browser.smoke
    - uv run python -m tests.browser.smoke --engine webkit
    - uv build
  tag:
    message: "Release {v}"
    signed: true
  notes: git-log-by-category
  modes:
    release:
      base: main
      prerelease: forbidden
      final: true
      inputs: []
      work_branch: in-place
      branch_ops: []
      merge_into: none
      tag_on: bump
      back_merge_into: none
      push: [HEAD:main, "{v}"]
      publish: none
  post_verify:
    - gh run list --branch main --limit 1
  caveats:
    image: "The container image is built only by CI's *Container image* job; the release's image check is that job's run on the release commit (post_verify)."
    deploy: "The maintainer's server deploys `main`, not tags: pushing the bump commit deploys it."
    pypi: "Not published to PyPI: the name `cairn` is taken there by an unrelated package."
  clean_paths: [dist/]
```

### Throwaway environment

`bin/throwaway.sh <cmd…>` runs `<cmd…>` against a disposable Cairn. It:

1. runs from the repo or worktree root;
2. creates a fresh state directory and removes it on every exit path;
3. redirects all app state into that directory: it drops every inherited `CAIRN_*` variable, then
   sets `CAIRN_DATA` (database, backups, attachments) and `CAIRN_CONFIG` (a `cairn.toml` that
   doesn't exist) inside it, `CAIRN_MODE=development` and a random `CAIRN_SECRET`, so real data
   and a stray `cairn.toml` are never touched;
4. runs the command inside it, so relative writes can't reach the worktree;
5. exercises the current tree: `uv sync --locked` on the tree every run, which installs it
   editable;
6. pins tool discovery back to the repo: its `.venv/bin` (`cairn`) first on `PATH`; `REPO_ROOT`
   is exported;
7. writes its own output to stderr and passes the command's exit status through.

The data directory starts empty: `cairn init` makes the database, and `cairn serve` makes it too.

### Where deferred work goes

A pass that decides not to fix something records it, and the destination is fixed:

| Home | Holds | Written by |
|---|---|---|
| `issues/{slug}.md` | deferred code work, from the `ISSUE.md` template, `status: unshaped`, `lane: public` | whoever defers it |
| `ROADMAP.md` | the ordered index: one entry per issue, its `**Seed:**` pointing at the `issues/` file | whoever defers it |
| `.security/issues/{slug}.md`, `.security/ROADMAP.md` | undisclosed security findings (gitignored) | whoever defers it |
| `spec/{slug}/` | work in flight | the lifecycle skills |
| the KB inbox | harness friction ("was this the skill's fault?"), as `friction` lines; never code follow-ups | the lifecycle skills |

An `issues/` seed is a candidate, not a contract. The feature step promotes it into
`spec/{slug}/GOAL.md`, and that is where appetite, non-goals and R-IDs get negotiated. A seed is
never copied into a GOAL verbatim.

## Invariants

The gate for every plan and the footgun list for every review. A plan walks only the sections its
change touches. A review grades every violation of a numbered section, lettered subsections
included, as CRITICAL; a violation of § Conventions is HIGH. Section and B-numbers cite
`spec/spike-0.1.0/DESIGN.md`.

### High-blast-radius paths (human gate)

A CONFIRMED finding in any of these files needs a human decision before the cycle lands; a plan
touching one always runs research. The list only widens: when code moves, add the new home and
never remove the old entry. Skills and templates cite this list and never copy it.

- `src/cairn/db/visibility.py`
- `src/cairn/db/editing.py`
- `src/cairn/auth/`
- `src/cairn/db/migrate.py`
- `src/cairn/db/migrations/`
- `src/cairn/backup.py`
- `src/cairn/bucket.py`
- `src/cairn/files.py`
- `src/cairn/web/mcp.py`
- `src/cairn/web/http.py`
- `src/cairn/web/__init__.py`

### 1. Visibility (`src/cairn/db/visibility.py`) — read before touching [human gate]

- **One rule, in one place** (B8): a person sees every public project and the private projects they
  own; a task is visible exactly when one of its homes is. Every read, whether a page, a fragment,
  `/api/v1`, `/mcp` or an attachment's bytes, goes through it. No route writes its own version.
- **Invisible answers like missing:** 404, never 403, so a private project's existence never leaks.
  That includes ids inside a request (a section, a project, a field), not only the path.
- A task's project chips show only the homes the viewer can see.
- **A dependency** ("A waits on B", `cairn.db.dependencies`) exists for a viewer exactly when
  they can see both tasks and neither is in the trash: its lists, its counts, a task's history
  and a refusal never name or count a task the viewer can't see, and naming one at either end
  is a 404. The rule is in that module alone.

### 2. Editing and the activity log (`src/cairn/db/editing.py`, `src/cairn/db/activity.py`) — read before touching [human gate]

- **One rule, in one place** (B19): `can_edit(conn, user, target, action)` asks visibility first.
  Every unsafe route, whether page, fragment, `/api/v1` or `/mcp`, calls `editing.require` before
  writing; a refusal is a 403 naming the rule. `tests/test_editing.py` walks every unsafe route and
  fails on one that doesn't ask; a new unsafe route joins its walk.
- **Templates draw from the same rule,** so a control appears only where the route will take it;
  anything else renders as plain text with the view-only marks (design §3 → Editing → The
  interface). Never a disabled control, never an error after the click. Every page and
  fragment reads answers its handler settled before rendering, with
  `http.settle(request, <action>=[ids], …)` from `editing.can_edit_many`: the list pages
  (a project's list, a team's page, My Tasks) and every fragment that redraws a row, in a
  number of statements that doesn't grow with rows (a page that draws more rows adds their ids
  there, never a read in a template), and the pane's, gathered in `pane_context` for its task,
  subtasks, homes and comments, settled with the list's when a page draws both. One keyword per
  question a template asks: `blockers=[…]` settles the blocker counts
  (`dependencies.blockers`) of the tasks whose blocked mark or tick's question is drawn, and
  the graph's arrows, whose ends are those answers' blocker ids (`routes/projects.py` →
  `graph_of`), and `task=[…]` only the task answers. A request asks each question once: what it has already
  settled is never asked again (`tests/test_rights_spent.py` holds surfaces to it). The
  `can_edit(id, action)` and `blockers(id)` template globals only read those answers: one
  nobody settled raises `http.Unsettled`, in tests and in production alike, so a handler that
  draws a new control settles it there.
- **A person's own view of a project's list** (its sort, grouping and column widths, List,
  Board or Graph, which sections and lanes they folded, and which tasks they opened to show their
  subtasks, kept in `cairn.db.views`) is not a change to the project or a task: setting, resetting, folding or
  opening it needs only that they can see the project, and writes no activity, which is why
  its five routes are in the route walk's allow-list. A project's
  default view is a project change: `editing.require` first, and an activity row on the
  project.
- **An API key carries exactly its owner's rights;** the MCP's tools call the same functions as
  `/api/v1`, as the key's owner. Nothing reaches the database around the rule.
- **Every change to a project, a task or the shared field library writes activity rows** (who,
  when, what changed, before and after, `via_api`) in the same transaction as the change. A
  library change's row is in `field_activity` and belongs to its field (and option), never to a
  project, so a task's history never shows one.
- Known limitation (recorded, not fixed): the task pane, comments, attachments, the project form
  and the field picker still read rights from SQLite during rendering →
  `issues/pane-rights-before-render.md`

### 3. The database (`src/cairn/db/__init__.py`, `src/cairn/db/migrate.py`, `src/cairn/db/migrations/`) — read before touching [human gate]

- **One process, one writer.** Every write is inside `with db.write() as conn:` (one
  `BEGIN IMMEDIATE` transaction behind a lock); reads use the per-thread `query_only` connections.
  Nothing slow (password hashing, rendering, file I/O) runs inside a write.
- **Migrations are additive.** A schema change is a new numbered `NNN_name.sql`; a shipped
  migration is never edited. A migration that would drop or rewrite stored data needs its own
  backup step, besides the automatic backup `migrate.py` takes before migrating a database that
  holds data (retention keeps that backup: § 5).
  A table other tables reference is never rebuilt in a migration, because foreign keys can't be
  turned off inside its transaction. A CHECK that only widens is edited in place in
  `sqlite_schema` under `PRAGMA writable_schema`, guarded so the migration fails unless the edit
  landed, and followed in the same file by DDL that re-parses the schema and bumps its cookie:
  `007_team_field.sql` is the example, and says why.
- **One process migrates at a time.** The app and every command that migrates (`init`,
  `invite`, `reset`, `restore`, `fixtures`) open the database through
  `cairn.db.migrate.open_and_migrate`, which holds an exclusive `flock` on `cairn.db.lock`
  beside the database from before it opens the file until its last migration commits; it
  refuses a database already open, since the open is part of the turn. Whoever starts first
  migrates, taking the backup before migrating; any other logs once that it is waiting, waits as
  long as that turn takes, then finds nothing pending. The lock file is opened read-only, so one
  another user left behind still works. Nothing else in `src/` imports `migrate`, the function
  or its module, under any name (`tests/test_migrate_together.py`). POSIX only, like the
  backups' lock.
- **The search index is kept by triggers** (`009_search.sql`), in the write's own transaction,
  never from Python. Nothing may write the indexed tables around them: never `INSERT OR REPLACE`
  (or `REPLACE`) into `task`, `project`, `user`, `team` or `comment` (`recursive_triggers` is off,
  so REPLACE's delete fires no trigger and the index drifts); a migration that rebuilds one of
  those tables recreates its triggers and `'rebuild'`s its index; and a searched column or one
  of those tables is never renamed without a migration that recreates its index (FTS5 reads its
  content by name). `PRAGMA quick_check` can't see an index out of step; only FTS5's
  `integrity-check` (with `rank = 1`) can. A query's words are read by the index's own
  tokenizer (`cairn.db.search.TOKENIZER`), so a migration that changes the tokenizer changes
  that constant too; `tests/test_search.py` holds the two together.
- **Schema conventions** are stated once, in `001_initial.sql`'s header: `STRICT` tables,
  `INTEGER PRIMARY KEY`, instants as UTC text `YYYY-MM-DDTHH:MM:SSZ` (`cairn.db.now()`), dates
  `YYYY-MM-DD`. One representation per kind of value.
- The pragmas in `cairn.db.PRAGMAS` hold for every connection; `optimize` runs only on the writer.

### 4. Auth (`src/cairn/auth/`, `src/cairn/web/__init__.py`, `src/cairn/web/http.py`) — read before touching [human gate]

- **Secrets are stored only as hashes:** passwords with argon2id; door tokens, door codes (salted
  with their token) and API key secrets with SHA-256. A secret is shown once, when made.
- **Doors** (B15) are single-use and bound to one email: any mismatch costs a try and gets the same
  message, never saying which part was wrong; a new door for an email revokes the open one.
- **A password set through a door or a reset bumps `session_epoch`**, ending every session.
- **CSRF** guards every unsafe method except `/api/` (bearer tokens) and `/mcp` (the key on every
  request). Session cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` outside development.
- **Rate limits are in memory, per process** (`auth/limits.py`), which is why one worker is the
  design. The client's address comes only from `http.client_ip`, which believes forwarded headers
  only from `CAIRN_TRUSTED_PROXIES`.
- **API keys are limited by wrong tries, per address,** at the token exchange and at `/mcp`
  alike: a right key costs nothing, and there is no per-key-id limit, so knowing a key's id can't
  hold up its owner.

### 5. Backups (`src/cairn/backup.py`) — read before touching [human gate]

- A backup is `VACUUM INTO` a `.partial` file, `PRAGMA quick_check` on the copy, then a rename; a
  failed run removes its partial file and keeps every good backup.
- Retention keeps the newest `backup_keep` ordinary backups (the scheduler's, Back up now's and
  `cairn backup`'s). The backup `migrate.py` takes before migrating, named `<stamp>-pre-v{N}.db`,
  is never counted against `backup_keep` or deleted by Cairn; it leaves only by hand. Its name is
  what marks it (`cairn.backup.before`), so ones from earlier releases are kept too.
- `cairn restore` checks a backup before using it and sets the current database (with its `-wal`
  and `-shm`) aside; it never overwrites one.
- `cairn restore --bucket` first fetches what the disk lacks: the backup (to a `.partial`,
  checked, renamed) and every file it names, each kept only under the hash its bytes have. Then
  it restores exactly as from the disk.
- A blob no attachment names is removed only after 30 days, so restoring a recent backup still finds
  its files. A backup run checks every blob its copy names.
- With a bucket set (`src/cairn/bucket.py`), a good run's last step copies its own backup: every
  file it names that the bucket lacks, then the backup (skipped if the bucket holds it), so a
  backup in the bucket never names a missing file. Cairn never deletes or overwrites anything in
  the bucket. A failed copy is logged and recorded with the run and leaves the backup good; the
  next good run's copy supersedes it.
- Runs on a host take turns, each whole (backup, retention, copy), under an exclusive lock on
  `backups/.copy.lock`, bucket or not, the backup `migrate.py` takes before migrating included.
  That is what makes a second run in the same second name its file after the first's is on disk;
  with a bucket, it also keeps a file two runs both lack from being put twice, and a run from
  pruning another's backup before it is copied. The backup before a migration runs inside that
  migration's turn (§ 3), so `cairn.db.lock` is always taken first and `.copy.lock` inside it;
  nothing takes them the other way.

### 6. Attachments (`src/cairn/files.py`, `src/cairn/web/routes/attachments.py`, `src/cairn/web/api/attachments.py`) — read before touching [human gate]

- Bytes are served only after the visibility check, with `nosniff` and the type Cairn detected from
  the bytes, never the one the browser sent; inline only for a PDF or a raster image. HTML and SVG
  are never served inline.
- Nothing on disk is named from user input: blobs live at `files/<aa>/<sha256>`, written once.
- Uploads stream to disk under `CAIRN_MAX_UPLOAD` and are refused while they stream in, not after.
  An upload through the MCP (`upload_file`) can't stream: the MCP transport reads its one
  request whole, bounded at 4 MiB before Cairn sees it; the rule is asked before its bytes
  are decoded, and their size is checked against the cap before any of them is written.
- **Cairn never fetches a link:** no unfurling, no remote favicons.

### 7. The MCP (`src/cairn/web/mcp.py`) — read before touching [human gate]

- Every request carries the API key itself, checked before any MCP handling. Wrong keys count
  against a per-address limit; a right key costs nothing (a standing connection sends it on every
  request).
- Tools are thin: each calls the `/api/v1` functions as the key's owner (§ 2), and a tool that
  changes data says so in its annotations (`destructiveHint`).

### 8. The interface (`src/cairn/web/templates/`, `src/cairn/web/static/`)

- **Every URL loads by itself:** `page()` renders the whole shell on a direct load and only the
  block on an htmx request; a component is one partial returned alone with `fragment()`.
- **Only a navigation runs a view transition:** htmx's `globalViewTransitions` is off, and a swap
  that takes `#view` to another page and pushes its URL asks for one (`transition:true`); every
  swap in place (a branch, the pane, a row, a redraw) runs none (`tests/test_view_transitions.py`).
  A task's subtasks open and close like a drawer, by their height (`cairn.js`).
- **A change to a task answers with the page,** drawn by the code that draws it on a load
  (`routes/tasks.py` → `redraw`) and morphed in; no route chooses what to draw from where the
  change came from, which page asked, who owns the task or "Show completed".
- **Built for every width from the start** (B18): one set of templates; touch targets at least 44
  px, form inputs at 16 px or more, nothing reachable only by hover or a key, safe-area insets at
  every edge. An element a document-level click listener reaches through a `data-*` hook is a
  `<button>` or an `<a href>`, or a tap never clicks it in WebKit (`tests/test_click_targets.py`).
  One exception, ruled: a project's Graph is wide-only. Below 720 px its canvas and the switch's
  Graph button hide, and a note shows in its place with a button back to the list
  (`projects/graph.html`); the list and the board stay the same project at every width.
- **The service worker precaches only `assets.shell(…)`, by `assets.VERSION`,** and never a page, a
  fragment or an API answer. `/a/` (attachments) is left to the network.
- **The search palette reads the search only through `/palette`** (`routes/palette.py`), which
  calls the same `search_for` as `/api/v1/search` and the MCP tool and adds nothing of its own
  but the marks; `/api/v1` still refuses a session cookie.
  The pane's "Blocked by" choices (`/t/<id>/blockers/choices`, `routes/tasks.py`) are the one
  other page that reads it: the same `search_for`, less the task and what it already waits on.
- Vendored scripts and fonts only; nothing is loaded from a CDN at runtime.
- Known limitation, declined: no colours in browsers without `light-dark()` (releases from before
  early 2024). Cairn doesn't chase older browsers until someone using one reports it →
  `issues/light-dark-fallback.md`

### 9. Tests

- **Tests never touch a real data directory:** pytest makes its own per test (`tests/conftest.py`,
  which also resets the rate limits); the smoke makes fresh ones under a temporary directory;
  `bin/throwaway.sh` does the same for anything else.
- The smoke and every server a test starts bind 127.0.0.1 only, and nothing follows a link off it.
- **CI runs every test exactly once,** in four parallel shards of whole test files
  (`uv run pytest --shard I/4`, one job each); lint and the check that the shards partition the
  suite run in a job of their own. The split is a rule, not a list, so a new test file needs no
  edit: `tests/shards.py` says how files are weighed, and how to rewrite `tests/shard-times.json`
  when the suite's shape drifts. Locally, `uv run pytest` runs everything.
- **The smoke jobs install the browser's system packages from a cache** keyed on the runner image,
  Playwright's version and the browser (`.github/browser-deps.sh` says how). The first job on a new
  image installs from the apt mirror, in two tries of 2 minutes at most, and keeps the files apt
  downloaded; later jobs install those files and never meet the mirror. A set a job can't use
  gets a warning, and that job installs from the mirror. To drop an entry, find it with
  `gh cache list --key browser-deps-` and remove it with `gh cache delete <key>`; the next job
  installs from the mirror and saves a fresh one.
- **Made-up people only:** fixtures, tests and docs use invented names at `example.org`.
- **Goldens:** `tests/golden/rows/` holds the lists' HTML and the editing rule's answers that
  `tests/test_row_html.py` compares against. A change that alters them on purpose rewrites them
  with `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, in a commit of its own, so the
  change shows as a diff of the goldens alone. They are the only fixtures a command writes.

### Conventions (same-commit rules)

- The version moves in every file the release recipe's `bump.files` names, in one commit; the
  release recipe's `gate` mirrors CI.
- Commits: `[category] Imperative summary`, a body that says why, signed. **No `Co-Authored-By` or
  other trailers.**
- A user-visible change updates `README.md` (or the `docs/` page it belongs to) in the same commit:
  a setting updates the README's table and `docs/deploy.md`'s; an API change `docs/api.md`; a tool
  change `docs/mcp.md`.
- A module added, moved or split updates `docs/architecture.md`'s map in the same commit.
- A design change updates § Invariants in the same commit. `spec/spike-0.1.0/` is frozen; it is
  never edited.
- Python: `from __future__ import annotations`, ruff at 100 columns (`pyproject.toml`), plain SQL
  in `cairn.db.<aggregate>` with the connection first. Module docstrings say what the module is for
  and why; comments say why, not what.
- Dependencies are pinned exactly in `pyproject.toml` and locked in `uv.lock`; a vendored
  script's version is in its URL in `src/cairn/web/assets.py` (`HTMX`, `SORTABLE`, `IDIOMORPH`)
  and moves with the file.
- Deleting files: the maintainer's shell blocks interactive `rm` (it suggests `del`). The one place
  this repo deletes with `rm` is a script removing its own `mktemp` directory (`bin/throwaway.sh`).
- `.security/` (gitignored) holds unremediated weaknesses, never the public tree.
- **This is a public repo:** no real people other than the maintainer, no accounts, host names,
  home paths, secrets, or paths into the operator's private notes, in its files, commits, issues
  or PRs.
- No spec R#/P# ids in source code.
- Read an id from request text with `cairn.ids.read`, never `int()` or `isdigit`; an integer too
  large to store answers as not found at the two edges (`web/__init__.py`, `web/mcp.py`).
- Point to a rule; don't restate it. A rule restated in N places is a same-commit obligation in all N.
- Prose and commit voice follow the existing docs: short, plain sentences that say what a thing
  does and why. Voice is hygiene, not a review finding.
