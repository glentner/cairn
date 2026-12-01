# Research 03 — the list's templates, script, styles, routes and smoke

Read-only survey of `main` @ 63cb502 for R5–R11 and Q5. Paths are repo-relative.

## 1. The list page (`src/cairn/web/templates/projects/list.html`)

- **Header** (`:17-41`): `.view__header.project__header` holds `.view__title` (icon, `h1`, the
  Public/Private pill, then the View only pill `:26`, drawn only when `not may_change`), then
  `.grow`, the project clip, the "Show completed" button, and for editors the settings button.
  `may_change = can_edit(project.id, "project")` once at `:14`; rights-before-render settles it.
- **Menus are popovers, not `<details>` or dialogs**: a button with `popovertarget="col-{id}"`
  opens `<div class="pop pop--menu" popover>` holding `.picker` / `.picker__item` buttons
  (`:60-81`). `cairn.js:192-228` places a `.pop` under its opener, flips it above when short of
  room, clamps it 8 px inside the viewport and follows scrolling. CSS `cairn.css:1185-1214`:
  fixed, 200-280 px wide, `max-height: min(360px, 60vh)` and scrolls; at phone width or a coarse
  pointer every `.picker__item` is 44 px tall (`:1968`). Settings and field edits open `#dialog`.
- **Column head** (`:53-91`): fixed cells are plain `<span>`s (`Task name`, `Assignee`,
  `Due date`, `:54`). Each custom field: a view-only viewer gets
  `<span class="list__col-name">` (`:58`); an editor gets `.list__col-btn` (name + chevron,
  `popovertarget="col-{id}"`) and its menu (Edit field…, Move left/right, Remove). `+` adds a
  field (editors). The head is hidden below 720 px (`cairn.css:1850`).
- **Show completed** (`:30-34`): `hx-get="/p/{id}[?completed=1]" hx-target="#view"
  hx-swap="innerHTML" hx-push-url`. `data-list-url` (`:16`) keeps the toggle for the pane's close
  button (`cairn.js:302-310`).
- **Where the sort control fits:** right after the View only pill inside `.view__title`
  (R8 "beside the pill, or where it would be"). Below 1100 px the `h1` is visually hidden
  (`cairn.css:1745`) and `.view__header` wraps at phone width (`:1804`), but `.view__title` itself
  doesn't wrap (`:238`): two pills plus a long label ("Budget, high to low") can overflow at
  320 px, so it needs `flex-wrap: wrap; min-width: 0` and a label with a max width and an ellipsis.

## 2. Grips and drag

- Task grip: `task_row.html:13,19`.
  `may_move = not mine and project is defined and project and can_edit(project.id, "project")`,
  so it depends on the project, not the task. Without a grip the row draws an empty `<span>`, which
  keeps the grid slot (desktop col 1; phone `> :first-child` is col 3, `cairn.css:1859`). Never
  hide the grip with `display: none`: the cells would shift one column.
- Section grip: `section.html:10` (`may_change`). Containers: rows `data-sortable-tasks`
  (`section.html:28`, editors only), sections `#sections[data-sortable-sections]`
  (`list.html:100`).
- `cairn.js:410-438` `sortables(root)`: one Sortable per `[data-sortable-tasks]`
  (`group: "tasks"`, `handle: ".task-row__grip"`, onEnd posts `/t/{id}/move` with the neighbours),
  and one on `[data-sortable-sections]` (`handle: ".section__grip"`, `draggable: ".section"`,
  posts `/s/{id}/move`). `htmx.onLoad` (`:441`) runs it on every swapped-in piece; `Sortable.get`
  stops a second instance. A sort change swaps `#view` whole, so old instances leave with their DOM.
- **Smallest change:** in the list render, omit `data-sortable-tasks` and the task grip while
  sorted. No Sortable is then made for rows and section drag is untouched. No JS change is
  needed. An optional one-line guard is `if (rows.closest("[data-sorted]")) return;`.
- **Catch: rows redrawn alone still draw a grip.** `add_task` (`routes/tasks.py:246-251`) and
  `row_context` (`:330-351`, used by `_changed`, subtasks and the pane's OOB copies, plus
  `attachments/changed.html:5`) pass `project` with no sort. While sorted, a completed, edited or
  added row would come back with a grip (it can't drag, since its container has no Sortable, but
  it breaks R6). Fix it in one place: `row_context` and `add_task` already know `p`/`project_id`,
  so they can pass `sorted` from the person's effective view, and `task_row.html` adds
  `and not sorted` to `may_move`. As a fallback, add `.list[data-sorted] .task-row__grip { visibility: hidden; }`.

## 3. htmx pattern for the per-person POST

- CSRF: `base.html:19` puts `hx-headers='{"x-csrftoken": …}'` on `<body>`, so every htmx
  request carries it. Plain forms include `components/csrf.html`. No new CSRF work.
- `page()` (`http.py:84-93`) returns the whole shell on a direct load and the block on htmx;
  `fragment()` (`:107`) is a bare component. List actions answer with `project_page(...)`
  (`routes/projects.py:94-98`), for example `create_section` (`:232-243`, form `hx-target="#view"
  hx-swap="innerHTML"`). `HX-Redirect` is used only by `_go` (`:134`, archive and the like).
- **Reuse `fields._list`** (`routes/fields.py:62-79`): it redraws the list "as the page shows
  it now", keeping `completed` from `HX-Current-URL` and an open `/t/<id>` pane beside it. A sort
  change needs exactly that. Move it beside `project_page` (e.g. `current_list`) so both modules
  share it. Because `list_context` would read the store, `GET /p/{id}` (and `/p/{id}/list`)
  render the same sort on a direct load (§ 8). The URL carries no sort and pushes nothing.
- **Routes** (all `project_or_404` first, so an unseen project answers 404, R14):
  - `POST /p/{id}/view`, body `sort=due:asc` | `sort=manual`. Needs no right and writes no
    activity. Answers the redrawn list.
  - `POST /p/{id}/view/reset` drops the person's settings for the project. Answers the list.
  - `POST /p/{id}/view/default`, body `sort=…` (the sort the editor sees, sent explicitly).
    Calls `editing.require(db.read, user, id, Action.PROJECT, "its default view")` before
    reading the body, which gives the 403 "Only this project's editors can change its default
    view." (`db/editing.py:183-192`). Writes one `activity.project(... "view", before, after)`
    row. Answers the list.
  - Buttons: `hx-post="/p/{id}/view" hx-vals='{"sort": "due:asc"}' hx-target="#view"
    hx-swap="innerHTML"`. Use **buttons, not radio inputs** (see 4).

## 4. `tests/test_editing.py`

- The walk (`:731-840`) visits every route handler's non-GET method. It skips keys in `ALLOWED`
  (`:694-706`) and `admins_only` handlers, fills path params from `values` (`:765-776`; it
  asserts "give this test a value for …" if one is missing; `project_id` is already there),
  posts the shared `form` (`:777-790`) as Bo, a non-editor, and asserts `can_edit` was asked from
  the worker thread, a 403, and an unchanged `iterdump()` snapshot and `data_version`.
- `ALLOWED` and its reason comment (`:691-706`): "Unsafe routes that don't ask `can_edit`,
  each for a reason: signing in and out, the doors, your own settings, theme and keys, making a
  project of your own, and adding to your own Inbox." It lists `/login`, `/logout`, both door
  routes, `/settings/password|theme|keys|keys/{key_id}/revoke`, `/projects`, `/inbox/tasks` and
  `/api/v1/auth/token`. **Add** `("POST", "/p/{project_id:int}/view")` and
  `(".../view/reset")`, and add "your own view of a project" to the comment. `/view/default`
  stays in the walk. Add `"sort": "due:asc"` to `form` so it is refused on the rule, not on a
  missing value.
- **Hidden blocker:** `edit_controls` (`:107-124`) treats any `hx-post=` except a comment's as an
  edit control (`"post": r'hx-post="(?!/t/\d+/comments")'`), and `<input`, `popovertarget="col-`
  and `data-sortable` as well. `test_a_non_editor_reads_plain_text` (`:429-461`) asserts
  `edit_controls(listing) == []` for Cy. Every viewer's sort control and the column-name sort
  buttons would fail it. Widen the exemption the same way comments were:
  `(?!/t/\d+/comments"|/p/\d+/view(/reset)?")`. Give the chooser popover a non-`col-` id
  (e.g. `view-{id}`). The editor half of that test still needs `"column menu"`, `"grip"` and
  `"sortable"` in manual order.
- `tests/test_fields.py:117,403` match `<span class="list__col-name">{name}</span>` exactly: keep
  that span (no attributes) inside the new sort button.
- Also: `test_project_editors_change_the_structure` (`:394-397`, grip/sortable present for
  editors) and `test_the_team_sees_content_controls…` (`:470`, `class="grip` absent for Bo).

## 5. The browser smoke

- `tests/browser/smoke.py`: class `Smoke` with `stepN()` methods, each returning a PASS reason
  and failing through `check()` / Playwright `expect` (`:90-99`). `main()` lists
  `(n, callable)` pairs (`:1346-1360`); the first failure skips the rest. Desktop contexts use
  `desk()` at 1440x960 (`:53,132`). `self.shoot(page, name)` writes `--shots` PNGs after
  animations settle (`:253-258`). Helpers: `settle`, `answered(page, ending)`, `titles_on`
  (`:136-187`).
- Phone: `tests/browser/step10.py` runs its own seeded data dir and server (smoke step 10, port
  8793). `phone()` gives 393x852 with touch, mobile and an iPhone UA (`:44,160-170`).
  `no_sideways()` (`:176`), `task_row()` (`:200`) and a 320/430 px sweep (`:454-480`) are
  there, and `--shots` adds dark and 1440/900 shots (`:482-500`). Nothing at 375 px yet.
- **No drag step exists anywhere in the smoke.** Drag is covered only by the route tests
  (`/t/{id}/move`, `/s/{id}/move`).
- Duration (CI run on main, 2026-12-01): about 68 s of steps (step 4 11.5 s, step 10 14.8 s,
  steps 11-12 about 10 s each). The job takes 6 min 45 s wall, mostly setup.
- `step10.seed` already suits sorting. Spring Workshop has Program (call 12-04, keynote
  undated, schedule 12-11) and Venue (two undated tasks), Ada is an admin and editor, and Bo is a
  non-editor. Manual order is call, keynote, schedule. Due ascending gives call, schedule,
  keynote; descending gives schedule, call, keynote (undated last both ways, R3).

## 6. Service worker and `assets.VERSION`

`src/cairn/web/assets.py:20-28` sets `VERSION = __version__ + sha256 of every file under static/`,
and pages ask for `cairn.css` / `cairn.js` with `?v=VERSION`. Any CSS or JS edit renames the
precache by itself (`routes/system.py:70`). Nothing to bump.

## 7. Q5 holds today

- Title in a row: `hx-post="/t/{id}" hx-swap="none"` (`task_row.html:24`).
- Checkbox: `hx-target="closest .task-row" hx-swap="outerHTML"` (`check.html:11`).
- Pane edits: an OOB row copy with `hx-swap-oob="true"` on `id="task-{id}"`
  (`task_row.html:16`, `tasks/changed.html:7`), replaced in place.
- Field cells: `hx-swap="none"` plus OOB value spans (`field_value.html:13,31-51`).
- Add-task: `hx-target="#rows-{sid}" hx-swap="beforeend"` (`section.html:32`), so the new row is
  appended at its section's end (`add_task` "a new task at the end of its section").

No row moves until the list is redrawn (reload, sort change, completed toggle, a column change
through `_list`). The one gap is the grip on those redrawn rows (see 2).

## Recommendation

- **Templates.** Add `components/view_control.html`, included after `list.html:26`:
  - The button: `.btn.btn--small.btn--quiet.view-sort`, `popovertarget="view-{id}"`, naming
    "Manual order" or "Due date ↑".
  - A `.pop.pop--menu` picker: each key a `.picker__item` (`is-on` plus a tick for the current
    one), an Ascending/Descending pair, "Clear sort" while sorted, "Reset to the project's view"
    while the person has their own setting, and "Make this the project's view" only `if
    may_change`.
  - All buttons, posting to `#view`.
  - In `list.html:54-58` the name cells become sort buttons: Task name, Assignee, Due date, and
    each field's `<span class="list__col-name">` wrapped in a button with an arrow drawn only on
    the sorted column. For editors the field chevron becomes its own `popovertarget="col-{id}"`
    button beside it.
  - `list.html` sets `data-sorted` on `.list`. `section.html:28` omits `data-sortable-tasks`
    while sorted. `task_row.html:13` adds `and not sorted`.
  - `list_context` supplies `sort`, `own_sort`, `sort_keys` and `sorted`. `row_context` and
    `add_task` supply `sorted`.
- **Routes.** In `routes/projects.py`: `POST /p/{id}/view`, `/view/reset` (allow-listed with a
  reason) and `/view/default` (`editing.require`, activity row). Each answers the shared
  "list as shown now" helper moved from `fields.py`.
- **JS.** None needed. Optionally guard `sortables` on `[data-sorted]`.
- **CSS.** Under `max-width: 719.98px` add `.view__title { flex-wrap: wrap; min-width: 0 }` and
  `.view-sort { min-width: 44px; max-width: 60vw }` with an ellipsis on its label. The 44 px
  height comes from the existing `.btn--small` rule (`cairn.css:1965`). Add a head sort-button
  style (reuse `.list__col-btn`) and `.list[data-sorted] .task-row__grip { visibility: hidden }`.
  For coarse pointers at 720 px and up, where the head shows, give the chevron the 44 px
  `::before` ring that `.section__toggle` uses (`:1972-1977`).
- **Smoke.** Add a new module beside `step10.py`, reusing its `seed`, `serve` and `phone`, as
  smoke step 14 on its own data dir and port (8794). Update the docstring's "steps 1 to 13".
  - Desktop (1440):
    - `sort-by-due-via-control`: the control reads "Manual order", pick Due date; Program
      reads call, schedule, keynote; the arrow is on Due date only; a reload keeps it.
    - `header-click-reverses`: schedule, call, keynote.
    - `drag-off-while-sorted`: no `.task-row__grip`, no `[data-sortable-tasks]`, and
      `Sortable.get` is null on the rows. `.section__grip` and `[data-sortable-sections]` are
      still there. Complete a task and its redrawn row has no grip.
    - `per-person`: Bo's list is still manual and he has no "Make this the project's view".
    - `clear-to-manual`: titles equal the pre-sort order and grips are back.
    - `reset` and `make-default`: Bo sees Ada's default after it is set.
  - Phone (375x812, touch, and the `no_sideways` sweep):
    - `phone-control`: the box is at least 44x44, the header doesn't scroll sideways, picking
      Due date sorts the rows, and there are no grips.
  - Shots: `sort-desk-light|dark` and `sort-phone-light|dark`.
  - Estimate: about 10-15 s more.
