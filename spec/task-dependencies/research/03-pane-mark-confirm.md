# Research 03: the pane, the row mark, the confirm, the smoke

Read against `main` (0c56a04) plus `feature/list-wide-columns` (row markup and CSS) and
`refactor/list-region-refresh` PLAN § 2 (every task change answers `redraw`). Line numbers are
`main`'s unless a branch is named.

## Recommendations

1. **The count is not a row column. Use a template global, `open_blockers(task_id)`,** fed the
   way `can_edit` is: `http.settle(request, tasks=…)` also answers every drawn id's open,
   visible, live blocker count in **one** statement into the request scope, and the global
   reads it, falling back to a one-id read for anything not settled (the pane's subtask
   lines, as `can_edit` already does there). Why not a column on `_ROW_COLUMNS`:
   - `LIST_QUERY`, `BENEATH` and `tasks.row()` bind no `:me` (`db/tasks.py` l. 54, 76, 252), so
     every caller, `api/read.py` l. 158 included, would change signature.
   - `TASK_VISIBLE` is hard-wired to alias `t` (`db/visibility.py` l. 28–31). The outer row is
     already `t`, so a correlated blocker subquery can't reuse it without editing
     `visibility.py`, a human-gate path.
   - A context dict (`blocked`, like `values` or `homes_of`) would need six producers
     (`list_context`, `branch_context`, `mine_context`, `team_page`, `person_page`,
     `pane_context`), and it would collide in `redraw`, which merges page and pane contexts
     (PLAN § 2: "a key the pane's context shares with a page's own context is renamed").

   Every list drawer and `expand_view` already calls `settle` with every drawn id
   (`projects.py` l. 249, `mine.py` l. 75, `teams.py` l. 37, `people.py` l. 29, `views.py`
   l. 210), so R9 costs a fixed +1 statement and no drawer changes. The set read can write
   `JOIN task t ON t.id = d.blocker_id … AND {TASK_VISIBLE}` with `TASK_VISIBLE` unchanged.
2. **The mark and the confirm both read the one global,** so they can't disagree.
   - `components/check.html`: `{% set waits = open_blockers(id) if not done else 0 %}` and,
     when `waits`, `hx-confirm="{{ waits }} open task(s) still block this one. Complete it
     anyway?" data-confirm-label="Complete anyway"`. That covers rows (every list) and pane
     subtask lines with no caller changes.
   - `done_button.html`: the same with `detail.id`, or the count of open entries in the pane's
     own `blocked_by` list.
   - Reopening never asks (`done` is set).
3. **The row mark goes inside `.task-row__name`, never as a direct child of `span.list__task`.**
   - On desktop, `.list__task` is a subgrid with fixed columns: grip, [lead], tick, name.
   - On a phone it is `display: contents`, its children placed by the row's grid, and
     `.list__task > :first-child` must stay the grip (list-wide-columns CSS diff).
   - An extra direct child would be auto-placed into a new grid cell or row: a taller row.

   Sketch, beside `.task-row__subs` and `.task-row__clip` (list-wide-columns `task_row.html`
   l. 53–62), right after the title:
   `<span class="task-row__blocked" role="img" aria-label="Blocked by 2 open tasks" title="…"><svg viewBox="0 0 12 12" aria-hidden="true">…</svg></span>`
   - CSS: `flex: none; display: inline-flex; color: var(--ink-3)`, the svg 12 px, as
     `.task-row__clip` (cairn.css l. 1720).
   - The icon is a glyph drawn for Cairn, inline SVG in `currentColor`. There is no sprite;
     see `components/attachment_icons.html` and `lock.html`.
   - Avoid the lock (it means view-only) and the chain (it means a link attachment, and the
     GOAL bans "link"). Something like a no-entry bar or an hourglass fits.
   - Icon only, no visible number, so it doesn't read like the clip's count or the subtasks'
     "1/3".
4. **The add control: an inline typeahead in the pane, not a popover and not a `<select>`.**
   Markup:
   - The input:
     `<input type="search" name="q" class="…add-task look…" placeholder="Blocked by… (a task's title)" aria-label="Add a task this waits on" autocomplete="off" hx-get="/t/{id}/blockers/choices" hx-trigger="input changed delay:150ms, search" hx-target="#dep-choices-{id}" hx-sync="this:replace">`.
   - The choices: `<div class="picker" id="dep-choices-{id}"></div>`, each choice a
     `picker__item` button with `name="blocker" value="{tid}" hx-post="/t/{id}/blockers"`,
     copied from `fields/picker.html` l. 22–28.
   - **Not wrapped in a `<form>`.** PLAN § 2's morph leaves alone a form whose field differs
     from what was drawn, but a bare input is reset by the redraw. So after an add the morph
     clears the box and the choices without any script.

   `GET /t/{id}/blockers/choices?q=` does the following:
   - `task_or_404`, then `editing.require(…, Action.TASK)`, as `fields.pick` does (l. 410–424).
   - `search_for(conn, me, q, kind="task", limit=8)` (`api/search.py` l. 41). This returns a
     `Page` of `TaskHit` (id, title, homes, completed, parent), already visible-only and not
     trashed.
   - It drops the task itself and its current blockers.
   - It keeps only hits whose title holds the words (`index.holds`), since R1 says "by its
     title" and tiers 5–6 match notes only (`db/search.py` `_TIERS`).
   - Each choice shows its title plus its first visible home, so equal titles can be told
     apart.

   Then:
   - `POST /t/{id}/blockers` (`blocker=`) and `POST /t/{id}/blockers/{bid}/remove`, mirroring
     the paths for homes and people. Both answer `redraw`.
   - Pane entries show completion as a still tick (`tick tick--still`, role=img), **not**
     `check.html`. Otherwise each entry becomes another complete control under R6.
   - § Invariants 8 says the palette reads search only through `/palette`. A second reader of
     `search_for` is allowed, but the plan should name it there.
5. **Touch targets (R1).** Don't copy `.chip__x`: it is 36 × 36 on touch (cairn.css l. 2205),
   which fails R1.
   - For remove, use the `::before` 44 px ring (l. 2193–2199: `button.tick`, `.fval__clear`,
     `.person-chip__btn`) or an `.icon-btn` (44 × 44, l. 2186).
   - The add input picks up 44 px from the `.add-task input` rule (l. 2191).
   - `.picker__item` is 44 px tall on touch (l. 2187).
6. **R3's refusal: a 400 `text/plain` via `_refuse(tasks.Invalid(msg))`,** shown as the toast.
   It changes nothing, and `redraw` only answers success. One catch: the toast drops any text
   of 240 characters or more (`cairn.js` l. 276), and titles run to 500 (`TITLE_MAX`).
   Shorten each title in the message (about 60 characters plus "…"), or the person sees
   nothing. The smoke's console watcher must allow this refusal by name: htmx `console.error`s
   every 4xx.
7. **The confirm's OK button is `btn--danger-solid`** (`layouts/app.html` l. 41), so it would
   be red. Decide whether "Complete anyway" should be red. If not, a one-line
   `data-confirm-tone` in the handler would change it.

## Evidence

**Where rows and complete controls are drawn**

| Where | Include | Row variable, source |
|---|---|---|
| Project list | `section.html` l. 55 → `task_branch.html` l. 14 → `task_row.html` | `step.task`: `tasks.for_project` (`LIST_QUERY`) and `tasks.beneath` (`BENEATH`) via `list_context` (`projects.py` l. 149–151) |
| Chevron answer | `views.expand_view` → `task_branch.html` | `tasks.row()` and `beneath` via `branch_context` (`projects.py` l. 210–211); settles l. 210. **Survives list-region-refresh** (non-goal there) |
| My Tasks | `mine/list.html` l. 49 | `tasks.mine` (`MY_TASKS_*`, l. 101–136) |
| Team page | `teams/team.html` l. 38 | `tasks.for_team` (`_open_tasks`, l. 150–170) |
| Person page | `people/person.html` l. 36 | `tasks.for_assignee` (same) |
| Row tick | `task_row.html` l. 45 (list-wide-columns) | `with id, done, target` |
| Pane subtask line | `task_detail.html` l. 123 → `subtask.html` l. 4 → `check.html` | `sub`: `tasks.subtasks` (`_DETAIL`, `t.*`, no row columns) |
| Pane button | `task_detail.html` l. 28 → `done_button.html` | `detail`: `tasks.get` (`_DETAIL`) |

All five list queries share `_ROW_COLUMNS` (l. 37–48). `_DETAIL` doesn't.

Controls drawn alone today: `tasks/changed.html` (`main == "done"`, `"subtask"`, `"row"`) and
`tasks/oob.html`. list-region-refresh deletes both. What remains drawn without the page:
- the chevron's branch fragment;
- `remove_home`'s last-home refusal, which answers the pane alone with `homes_note`
  (`tasks.py` l. 736–742);
- the pane-only redraw on non-list pages;
- the plain pane GET.

All of them go through `settle` or `pane_context`, so the global reaches each one.

**The soft confirm** (`cairn.js` l. 180–198):
- It runs on `htmx:confirm` when there is a question. It calls `preventDefault`, fills
  `#confirm-question` and the OK label from `data-confirm-label`, and sets
  `returnValue = ""`.
- On `close`, it calls `issueRequest(true)` only when `returnValue === "ok"`.
- Escape (the dialog's `cancel`), a backdrop click (l. 196) and Cancel (autofocused, so Enter
  cancels) all close the dialog with no request, and nothing changes.
- `issueRequest(true)` only skips the question. The request carries nothing extra (htmx 2.0.11
  adds `HX-Prompt` only for `hx-prompt`), so the server can't tell a confirmed completion from
  any other. That's right for R6: the asking is purely client-side, and the API and MCP are
  untouched.
- The `x` key clicks the row's or the pane's tick (l. 84–85), so it asks too.
- Only `#dialog` is closed by swaps (l. 156–165). A redraw doesn't dismiss `#confirm`.
- The fold hold on `htmx:confirm` (l. 414–419) is deleted by list-region-refresh.
- The precedent is `section.html` l. 31, a conditional `hx-confirm`; smoke `palette.py`
  l. 416–424 drives `#confirm`.

**Refusals today:**
- `_refuse` answers 400 `text/plain` (`tasks.py` l. 529–531), and `editing.require` answers 403.
- `htmx:responseError` toasts 400, 403 and 413 replies under 240 characters, and resets an
  input to `defaultValue` (`cairn.js` l. 273–282, `#toast` in `layouts/app.html` l. 59).
- htmx 2 doesn't swap a 4xx. A 404 is silent.
- `remove_home`'s refusal is a different shape: a 200 pane with an inline
  `field-note--soft role=status` (`task_homes.html` l. 37). R3 prefers the toast, which needs
  no pane plumbing.

**Existing pickers:**
- Homes and people are native `<select class="chip-add">` (`task_homes.html` l. 22,
  `task_people.html` l. 17). They're unusable for thousands of tasks.
- Field values use a `.pop` popover that loads on `toggle` (`field_cell.html` l. 10–12;
  `.pop` cairn.css l. 1365, fixed position, max-width 280 px). The popover is fine on desktop,
  but on a phone the pane is a full sheet and a fixed popover can sit under the keyboard.
  Inline is simpler.
- No picker has arrow-key navigation: Tab moves between items. `palette.js` is a dialog-bound
  closure, not reusable.

**The row at 375 px** (list-wide-columns):
- The grid is `28px minmax(0,1fr) auto` over two rows, and `.task-row__name` sits at grid
  column 2, row 1.
- `.task-row__name` is a nowrap flex row with gap `--s2` and `min-width: 0` (l. 751). The title
  input is `field-sizing: content; max-width: 100%; min-width: 2ch` (l. 753–760), so it shrinks
  first.
- In My Tasks the title is `min-width: min(14ch, 50%)` and the chips are `max-width: 45%`
  (l. 1049, 1642).
- A `flex: none` 12 px mark adds about 20 px of inline size and no height, the same as
  `.task-row__subs`. Check that it causes no sideways scroll with `no_sideways`.

**The smoke:**
- A step module looks like `tests/browser/subtasks.py`:
  - a docstring with the command lines, `PORT`, `DESK`/`PHONE` (375 × 812);
  - `seed(data)` (`step10.seed` plus extras through `cairn.db`);
  - one `step(browser, base, world, shots)` that prints `  ok  name: what` per check and
    raises on failure;
  - `main()` with argparse (`--port`, `--shots`, `--headed`) that serves through
    `step10.serve(data, port)`.
- Helpers: `sorting.phone` and `sorting.settle`, and `no_sideways` (`scrollWidth <= innerWidth`,
  l. 167).
- `smoke.py` adds a `stepNN` method with `redirect_stdout` and the port constant (l. 59–62,
  809–826).
- Ports: list-wide-columns uses 8798 (step 18) and list-region-refresh plans 8799 (step 19,
  `tests/browser/redraw.py`). **Use 8800, as step 20.**
- Shots: `subtasks.py` l. 411–420 loops `("light", "dark") × (desk, phone)` with
  `new_context(color_scheme=…)` and `shoot(page, shots, name, full)`. The GOAL's evidence is
  that loop over the pane and over a list with a marked row: 8 shots.
- Touch size: `bounding_box()["height"] >= 44` for real boxes (`palette.py` l. 438, 756). A
  `::before` ring is invisible to `bounding_box`, so probe it with `elementFromPoint` at ±21 px
  from the centre (`subtasks.py` l. 362–369).
