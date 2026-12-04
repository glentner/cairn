# How Cairn is put together

One Python process, one SQLite file, server-rendered HTML with htmx. This page is the map;
each module's docstring says the rest.

```
src/cairn/
├── config.py           settings: CAIRN_* env over cairn.toml over defaults
├── ids.py              the one reader of an id from request text: digits within SQLite's
│                       range; digits no row id can be read as an id no row has
├── db/                 plain SQL, one module per aggregate; no ORM
│   ├── __init__.py     Database: one writer (BEGIN IMMEDIATE) + a read-only connection per thread
│   ├── migrate.py      numbered .sql files, PRAGMA user_version, a backup before migrating data
│   ├── visibility.py   who sees what (B8); editing.py, who changes what (B19)
│   ├── activity.py     the activity log: one row per field changed
│   ├── dependencies.py what a task waits on: one relation read from both ends, the rule
│   │                   that both tasks are seen and live, and the check that no loop forms
│   ├── views.py        view settings, per project and person (List, Board or Graph among them);
│   │                   ordering.py, a list's sort, grouping.py, its lanes inside each
│   │                   section, and widths.py, each column's width (the person's, the
│   │                   project's, or its starting width)
│   ├── attachments.py  files and links on a task or project (B22); blob upkeep
│   ├── search.py       a query's words, one streaming statement per kind and tier, excerpts,
│   │                   and the palette's marks
│   └── migrations/     001_initial.sql holds the whole schema and its conventions; 009 the search
│                       index (FTS5) and the triggers that keep it current
├── auth/               passwords (argon2id), doors, sessions and tokens (JWT), rate limits
├── backup.py           VACUUM INTO, quick_check, the blob check, retention, the scheduler
├── bucket.py           the S3-compatible bucket backups are copied to: put, get, list, signed
├── files.py            attachments' bytes: the content-addressed store, type detection, links
├── cli/                `cairn …` subcommands, one small CmdKit Application each
└── web/
    ├── __init__.py     create_app(): lifespan, auth, CSRF, templates, static files
    ├── http.py         route decorators, page()/fragment(), Form, DB/Config dependencies
    ├── assets.py       the static shell and its version, for pages and the service worker
    ├── filters.py      Jinja filters: relative dates, initials, Markdown, colours
    ├── timeline.py     a project's graph's geometry: scale, lanes, nodes, arrows; pure
    ├── routes/         one module per area, each ending in ROUTES = [...]; views.py, how
    │                   each person sees a list, and the list redrawn as the page shows it;
    │                   people.py, a person's page (templates/people/), as teams.py a team's
    │                   palette.py, the search palette's answer (templates/palette/)
    ├── api/            the JSON API under /api/v1: msgspec schemas, shape, read, write, token,
    │                   attachments, fields (the field library and a project's columns),
    │                   search (one function for the route and the MCP tool)
    ├── mcp.py          the MCP at /mcp (FastMCP, mounted here): tools over api/'s functions
    ├── templates/      layouts/, components/ (one partial per component), and views
    └── static/         cairn.css, cairn.js, palette.js (the search palette, Cmd/Ctrl+K), vendored
                        htmx, idiomorph and SortableJS; the mark (cairn.svg),
                        icons/ (favicon and app icons, and in icons/<colour>/ a copy for each
                        site colour, drawn by bin/site-icons.py), fonts/ (Nunito 800 and its OFL)
```

## Conventions

**SQL.** Functions in `cairn.db.<aggregate>` take the connection as their first argument and
return `sqlite3.Row`s (or a small frozen dataclass, like `User`). Reads use `db.read`; writes
happen inside `with db.write() as conn:`, which is one `BEGIN IMMEDIATE` transaction. Nothing
slow (password hashing, rendering) runs inside a write. Instants are UTC text
(`'YYYY-MM-DDTHH:MM:SSZ'`, `cairn.db.now()`), dates `'YYYY-MM-DD'`.

**Schema changes** are a new `NNN_name.sql` in `db/migrations/`. Migrating a database that
already has data writes a backup first, automatically. The app and every command that migrates
open the database through `cairn.db.migrate.open_and_migrate`, one at a time under a lock on
`cairn.db.lock`, so two starting together apply each migration once.

**Visibility** is one rule in one place (`cairn.db.visibility`): a user sees every public
project and the private projects they own; a task is visible when one of its homes is.

**Editing** is one rule in one place too (`cairn.db.editing.can_edit(conn, user, target,
action)`), and it asks visibility first. Every write route, page, fragment or `/api/v1`, calls
it (`editing.require`) before writing: a refusal is a 403 naming the rule, plain text for htmx
(shown in the toast), `{"error": …}` for the API. Templates draw from the same rule, so a control
appears only where the route will take it; anything else renders as plain text. Every
handler settles the answers its templates draw from before it renders (`http.settle`, from
`editing.can_edit_many`, each question once per request), and the blocker counts of the tasks
whose blocked mark or complete control it draws (`settle(…, blockers=[…])`, from
`dependencies.blockers`). Templates read
them through the `can_edit(id, "task")` and `blockers(id)` globals, `can_edit`'s arguments in
its own order, which never read the database: an answer nobody settled raises
`http.Unsettled`. AGENTS.md § Invariants 2 says more.
`tests/test_editing.py` walks every unsafe route and fails on one that doesn't ask. A person's
own view of a project's list (its sort, grouping, column widths, List, Board or Graph, folds and open rows,
`routes/views.py`) needs only visibility; a project's
default view is a project change (AGENTS.md § Invariants 2).

**Activity.** Every change to a project or task writes `cairn.db.activity` rows (who, when,
field, before and after as JSON, `via_api`) in the same transaction, one line per mutation:
`activity.task(conn, actor(request), task_id, "title", before, after)`. A change to the shared
field library writes `activity.field(...)` rows, in `field_activity`: they belong to the field
(and option), not to a project, so a field's history is found from the field whichever projects
show it.

**Search.** Five FTS5 tables (`009_search.sql`), one per kind, index the text search matches
on: tasks' titles and notes, projects' names, people's names and emails, teams' names and
descriptions, comments' bodies. Triggers on those tables keep the index current inside each
write's own transaction, so no writer calls anything for it; AGENTS.md § Invariants 3 lists
what would bypass them. Everything that decides whether a row may be shown (visibility, the
trash, deleted comments, disabled people) is read from the base tables when searching, in the
statement that applies the limit (`cairn.db.search`), so a project going private needs no
reindex. `api.search.search_for` shapes the answer for `GET /api/v1/search`, the MCP's
`search` tool and the palette's `GET /palette` (`routes/palette.py`), which marks each title
and excerpt by `cairn.db.search.highlight`: FTS5's `highlight()`, the index's tokenizer and
the search's own MATCH. A task pane's "Blocked by" offers its choices from the same `search_for`
(`/t/<id>/blockers/choices`, `routes/tasks.py`).

**Routes.** Handlers are plain functions; `cairn.web.http.get/post/…` run them in a worker
thread. Ask for `db: DB`, `config: Config`, `data: Form`, `request: Request`, and path values
as `FromPath[int]`. `request.user` is the signed-in `User`.

**Views and fragments.** A view template starts with `{% extends layout %}` and fills
`{% block main %}`; `page()` makes it the whole app shell on a direct load and only the block
on an htmx request, so every URL loads by itself. A component (a row, a cell, the pane) is
one partial under `templates/components/` and is returned alone with `fragment()`.
A project's list draws each top-level task as its branch (`components/task_branch.html`):
its row (`components/task_row.html`, whose second cell is the chevron, or an empty lead cell)
and, under a task the person opened, its subtasks as rows of their own, at any depth. Which
tasks a person opened is `expanded` in their view of the project (`cairn.db.views`); the rows
under them come from one walk (`tasks.beneath`), and `routes/projects.py`'s `branch_steps`
flattens each branch into open and close steps that the partial draws in one loop, so no depth
recurses. A chevron posts to `/p/<id>/view/expanded/<task>` and gets the branch back.
A project's board (`projects/board.html`, while the person's view says Board) draws the same
context (`list_context`) a second way: a column per section, a card per top-level task
(`components/task_card.html`), no subtask. A row and a card draw their marks (avatar, due date,
what the task waits on, its subtasks) with the same macros (`components/task_marks.html`).
A drag in either is one Sortable setup in `cairn.js`: each list of tasks (the list's rows, the
board's columns) draws where a drop on it posts and what it sends (`data-drop-path`,
`data-drop-values`), and whether it keeps an order of its own (`data-no-reorder`, a sorted
board's column, whose drop names no neighbours and lands last); a refused drop goes back.
While a list's row or section is dragged, the view doesn't scroll sideways (`cairn.css`, keyed
on SortableJS's ghost class, which a drag sets and a press doesn't), so neither SortableJS's
autoscroll nor the browser's moves a list scrolled sideways; it still scrolls up and down, and a
board, whose columns scroll sideways, keeps both. Where scrollbars take room, the sideways bar
goes for the drag, and a list scrolled to within its height of the bottom may move by up to that
height as the drag starts; with overlay scrollbars nothing moves.
Grouped, a board's columns are the grouping's values across every section: `list_context`
splits the whole list once with `grouping.splitter(...)(rows, every=True)`, which adds each live
option of a single select and "No value" though no task holds them (`value_lanes`). A drop
there posts the column's value to the field's own route (`/t/<id>/fields/<field>`), as the
pane's edit does; by assignee or owning team (`Group.action` is None) the board only shows.
A project's graph (`projects/graph.html`, while the person's view says Graph) draws the same
top-level tasks a third way, as one SVG on a timeline: a lane per section (grouped, per value,
as the board's columns), each task at its
due date or in the tray left of the axis, a milestone's rule, and an arrow from each blocker to
the task that waits on it. Every position comes from `web/timeline.py`, a pure module (no
database, no request, no markup) that `project_page` calls once with the rows, the lanes and
the blockers the page already settled for the blocked marks (`Blockers.ids`): the arrows cost
no statement of their own. A node drags by whole days, into its lane's tray and out of it,
with a mouse or a pen (cairn.js), where the viewer may change the task's content; the drop posts
the date, or none, to the task, as the pane's date field does, through the list's and the board's own drop (`dropped`). Below 720 px the page
shows a note pointing to the list instead.
A change to a task answers with the page: `routes/tasks.py`'s `redraw` draws the list the page
shows as the change is sent (`Cairn-List`, the list's own URL) and the pane's task
(`Cairn-Pane`), by their GET routes' own functions, in `layouts/redraw.html`, and names both
back. idiomorph merges it into `<main>`, which keeps focus, scroll, the pane and whatever the
person holds and hasn't sent (a changed field, a `<details>` opened or closed, an open menu, and
a column's width the page set: a variable on the list, held until a drawn list agrees or its save
is answered). What a control in use loads for itself, an open picker's choices or a typed
search's, stays as shown, and once the redraw has settled the control asks again by its own
request, as opening or typing does (the search's `hx-sync` lets the newest ask show). What is
in use is read after the answer's own handlers have run, so a search a pick has cleared is
drawn empty and asks for nothing. A region that has moved on since the change was sent keeps what it shows, and the
app's dialog closes only when the change came from it. No route chooses what to draw from where the change came from, which page asked, who
owns the task or "Show completed" (read from the list's URL alone), so what a person sees after
a change is what a reload would show, every row. Beside a page with no list the pane comes back
alone; with no pane either, nothing (204). Changes take turns (`cairn.js`); a read never waits
for them, and of two reads of `<main>`'s regions under way, the later wins (the earlier's answer
is dropped).

**Forms and CSRF.** htmx requests carry the CSRF token in a header (set on `<body>`); plain
forms include `components/csrf.html`. `/api/` routes take bearer tokens and skip CSRF; their
bodies are msgspec Structs in `cairn.web.api.schemas`, and `docs/api.md` is the API's guide.

**The MCP (B20).** FastMCP's streamable-HTTP app is mounted at `/mcp` in the same Litestar
app (`cairn.web.mcp`), stateless and answering JSON, its session manager run inside Cairn's
lifespan. Every request carries the API key itself (`Bearer ck_<id>.<secret>`), checked like
the token exchange before any MCP; only wrong keys count against `/mcp`'s own limit, per address,
as at the exchange: a right key costs nothing, and a burst of wrong keys meets the same limit as
keys sent one at a time (`docs/mcp.md` says how). Each tool calls the same functions as
`/api/v1` (`api.read`, `api.write`, `api.attachments`, `api.fields`, `api.search`) as the key's
owner, so visibility and `can_edit` decide and changes log `via_api`. `/mcp` is outside CSRF
and the session auth; `docs/mcp.md` is its guide.

**Attachments (B22).** A file's bytes live once in `CAIRN_DATA/files/<aa>/<sha256>`
(`cairn.files.Store`), a `blob` row each; an `attachment` names a blob or carries a link, on a
task or a project. Uploads are async handlers that ask the rule first, then stream the
multipart body straight to disk under the size cap (`routes/attachments.py` →
`receive_form`); they and their lists' GETs are mounted in a router whose body limit is the
cap (`upload_router`). Files are served only after the visibility check, `nosniff`, with the
type detected from their bytes, and inline only for a PDF or a raster image. The viewers
(CSV, Markdown, text highlighted by Pygments, images, the browser's PDF viewer) render on
the server and escape everything; links are never fetched. The service worker leaves `/a/`
alone. A backup run checks every blob its copy names; the scheduler removes blobs nothing
names only after 30 days.

**Phone and installable (B18).** One set of templates for every width; cairn.css → "Layout
by width" has the three layouts (wide 1100 px and up: three zones, the pane lying over the
list's right side so the list never narrows; medium: a top bar whose
mark opens the sidebar as a drawer, and the pane as a sheet from the right; narrow, below
720: one column, the task as a full-screen sheet with a back control, rows folding their meta
under the title, quick-add floating) and the touch rules (44 px targets, 16 px fields, nothing
only on hover, `env(safe-area-inset-*)` at every edge). A new template is built for both from
the start. From 720 px a list fills its view; a project's list keeps a floor for its titles, so
one with many field columns scrolls sideways, with each line's task column (`.list__task`), its
section and lane heads, add rows and empty state, and the project's header and archived notice
pinned at the view's left edge (the project's own box takes none, `display: contents`, so its
header and notice are lines of the view); a `focusin` listener in
`cairn.js` scrolls a control focused under the pinned column out beside it. Each field column starts
as wide as what it holds (`fields.widths`: dates, numbers and text by type, a column of labels by
its widest label), set on the list as `--field-cols`. `/manifest.webmanifest`, `/sw.js` and
`/offline` (`routes/system.py`) are public; the worker precaches only `assets.shell(…)`, by
`assets.VERSION`, and never a page, a fragment or an API answer. A site's name
(`CAIRN_SITE_NAME`) ends every page title and names the installed app; its colour
(`CAIRN_SITE_COLOUR`) picks the copy of the icons the pages, the manifest and the worker name
(`assets.icons(colour)`). A browser session lasts 30 days and renews itself, a day at a time, in one
response hook (`auth/sessions.py` → `renew_session`), with the `session_epoch` check intact.

**Feel.** Colours are the twelve pastel names (`sky`, `lilac`, … `slate`); `{{ name | colour }}`
gives the class that sets `--tint`, `--tint-ink` and `--tint-dot`. Spacing uses `--s1`…`--s8`,
radii `--r1`…`--r3`, motion `--fast`/`--mid`/`--slow` with `--spring`. The mark is one
component, `components/cairn_motion.html` (`cairn(size, motion)`): three stones coloured by
`--stone-1`, `--stone-2` and `--capstone` (the capstone takes `--tint-dot` beside a project), and
its motions `settle`, `cascade` and `loading`. The wordmark alone uses `--font-brand`.
Each colour token holds its light and dark values (`light-dark()`); `color-scheme` on `:root`
picks one, from the device or from the person's choice in Settings, which `base.html` writes
as `data-theme` on `<html>` (`user.theme`).

## Working on it

```sh
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest
CAIRN_MODE=development CAIRN_DATA=./data uv run cairn serve
uv run python -m tests.browser.step10 [--shots DIR]   # §5 step 10 on a phone
uv run python -m tests.browser.sorting [--shots DIR]  # step 14, sorting a list
uv run python -m tests.browser.grouping [--shots DIR] # step 15, grouping a list
uv run python -m tests.browser.subtasks [--shots DIR] # step 16, subtasks in a list
uv run python -m tests.browser.palette [--shots DIR]  # step 17, the search palette
uv run python -m tests.browser.columns [--shots DIR]  # step 18, a list wider than its view
uv run python -m tests.browser.redraw                 # step 19, a change morphed into the page
uv run python -m tests.browser.smoke [--shots DIR]    # every step, PASS or FAIL per step
uv run python -m tests.browser.smoke --engine webkit  # every step in WebKit, Safari's engine
uv run python -m tests.bench.search                   # search's timings on a full-size database
uv run python -m tests.bench.redraw [--browser PORT] # a tick's cost at 300 rows, raw and gzipped
CAIRN_MODE=development CAIRN_DATA=./data uv run cairn fixtures   # a made-up committee
bin/throwaway.sh <cmd…>                               # <cmd…> against a disposable Cairn
uv run bin/site-icons.py                              # redraw icons/<colour>/ from icons/
```

The browser smokes under `tests/browser/` drive a real headless browser through Playwright
(a dev dependency): Chromium by default (`uv run playwright install --only-shell chromium` once),
or WebKit, Safari's engine (`--engine webkit`, or `CAIRN_SMOKE_ENGINE=webkit` for a step run
alone; `uv run playwright install webkit` once). `tests/browser/engine.py` is the one place that
chooses: every step launches through it, and it lists the checks WebKit makes differently. CI runs
the smoke in both (WebKit's in two halves of steps, `--steps 1-17` and `--steps 18-26`), and
pytest doesn't collect them. What only a person with a phone can check is
in [`iphone.md`](iphone.md).

The search bench (`tests/bench/search.py`) builds a database of the size search is held to
(25,000 tasks, 100,000 comments) in a temporary directory, times searches through the app
for three kinds of searcher, and fails at 200 ms; it also prints what the index costs a task
save. The redraw bench (`tests/bench/redraw.py`) ticks a task on a list of 300 rows with a pane
open, through the app in process, and prints the answer's server time and bytes, raw and
gzipped, beside the list's and the pane's loads; `--browser PORT` also times the answer's swap
in headless Chromium. It sets no bound (`spec/list-region-refresh/MEASURED.md` has its numbers
on the cycle's base and head). pytest doesn't collect either bench. `AGENTS.md` holds the rules for changing any of this.
