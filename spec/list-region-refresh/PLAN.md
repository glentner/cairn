# PLAN — Answer an edit by redrawing the list and morphing it in, not by routing rows by hand

> **Status:** Signed off 2026-12-02 (GOAL Q3–Q5 recorded at the sign-off) · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/) ([`00-digest.md`](research/00-digest.md) first). Every design element
> traces to a GOAL R-ID.

## 1. Summary

A change to a task answers with the page, drawn by the function that draws it on a load: the list
its own URL names, and the pane if one is open. One function in `routes/tasks.py`, `redraw`,
picks that function from the list's URL, and the page merges the answer in one morphing swap of
`#main` (idiomorph's htmx extension, vendored). Every route that answers a task change returns
`redraw(…)`, so `_around`, its grid of cases and every out-of-band row copy go, about 370
production lines, against about 105 added. The app compresses its answers with gzip (GOAL Q5).
Four phases: the mechanism on the two commonest changes, every other change with the deletions,
the smoke's error gate and its new step, then compression and the measurement.

## 2. Design

### The page, redrawn (`src/cairn/web/routes/tasks.py`)

`redraw(request, conn, **marks) -> Template` is the whole server side:

- **Which list.** The list's own URL, as the page names it in `data-list-url` (the URL closing
  the pane returns to: `/p/<id>`, `/`, each with `?completed=1` when "Show completed" is on,
  `/teams/<id>`, `/people/<id>`). `cairn.js` sends it on every htmx request as the header
  `Cairn-List`, from the `htmx:configRequest` handler that already reads `data-list-url` for the
  close button. The path picks the page's drawer, the function its GET route calls:
  `project_page` (`routes/projects.py`), `mine_page` (`routes/mine.py`), and `team_page` /
  `person_page`, which `routes/teams.py` and `routes/people.py` split out of their GET routes the
  way `mine_page` already is. "Show completed" is the URL's `completed` (R3: nothing else forces
  it on). The list URL comes from the client, so it is checked as a load checks it (§ 1), but a
  change has already been written by then: a list the viewer can no longer see (a project made
  private, a person disabled mid-session) answers the pane alone, never a 404 after a committed
  write. A path with no drawer is a programming error and raises (a test holds every template
  that carries `data-list-url` to a drawer), so a future view can't fall through silently.
- **Which pane.** The page's URL (`HX-Current-URL`) is `/t/<id>` while a pane is open; that task,
  if the viewer can see it, is drawn beside the list with `pane_context`, `back` being the list's
  project when that is one of the task's homes, and `mine` on every list that isn't a project's.
  `open_id` marks its row as a load of the pane does.
- **The answer.** `page()` with the layout `layouts/redraw.html`, which draws the `<title>` (so a
  renamed pane task renames the tab and the top bar) and exactly what `<main>` holds in
  `layouts/app.html`: the view section with the main block, the pane's resize handle (a component
  both layouts include, `components/pane_handle.html`), and the pane with the pane block. The
  response headers say where it goes: `HX-Retarget: #main`, `HX-Reswap: morph:innerHTML`,
  `HX-Push-Url: false`, and `Cairn-List` echoes the list it drew. One answer shape for every
  change, from every control; no control's `hx-target` changes. A page whose view isn't a list
  (no `data-list-url`: settings, admin, a field's page, with a task opened over it from the
  palette) has nothing to redraw but its pane: the answer is the pane alone, `HX-Retarget:
  #pane`, the same morph; with no pane either, 204.
- **Marks.** Two marks name a task the person just acted on, for the motion only: `just_done`
  (the tick's bloom, `components/check.html`) and `added` (a new row's `is-fresh`, in
  `task_row.html`, as My Tasks already does for its quick-add). Both become task ids compared in
  the template, so a whole list can be drawn with them.
- **The list templates draw the pane.** `teams/team.html` and `people/person.html` draw an empty
  pane block today; they draw `task_detail.html` when `detail` is set, as the project's list and
  My Tasks do. A key the pane's context shares with a page's own context is renamed on the page's
  side (the person's page's `teams`, which `pane_context` also sets); R1's test finds any other.
- `views.current_list` is this function's project-only ancestor; the view and column routes in
  `routes/views.py` and `routes/fields.py` call `redraw` instead, and `current_list` goes. Its
  `completed or task completed` rule goes with it (R3).
- The redraw costs a list load plus a pane load (R7): the drawers already settle their rows'
  rights in one statement set (§ 2) and read the view store once.

### Every change answers the page

Each route in R1's list keeps its checks and its write, and its answer becomes `return
redraw(request, db.read, …)`: `update_task`, `complete_task` (`just_done=` the task), `add_task`
(`added=` the new task), `add_subtask`, `trash_task`, `restore_task`, `move_task` (204 today),
`add_home`, `remove_home` (its refusal for the last home keeps answering the pane with its note,
which changes nothing), `restore_value`, `fields.set_value`, `fields.toggle_option`, the task
side of `routes/attachments.py` (upload, link, trash, restore), and `mine.add_to_inbox`.
Inventory and line numbers: [`research/02-inventory.md`](research/02-inventory.md) § 1.

Unchanged (non-goals): notes, comments, people, an attachment's rename, a project's
attachments (`project_clip`), sections, the column dialog, and the chevron (`expand_view` and
`branch_context`, a change to the person's view).

### The merge (`static/js/cairn.js`, `templates/base.html`, `layouts/app.html`, `assets.py`)

- **Vendored:** `static/js/idiomorph-ext.min.js`, idiomorph 0.8.0 with its htmx extension, 0BSD
  (the GOAL's "BSD licence": Zero-Clause BSD). `assets.IDIOMORPH =
  "/static/js/idiomorph-ext.min.js?v=0.8.0"`, in `SHELL`; its script tag after htmx in
  `base.html`; `hx-ext="morph"` on `<body>`; the README's vendored-licences line names it.
- **`<main hx-sync="#main:queue all">`** in `app.html`: requests from the view and the pane queue,
  so a slow write's answer can't land after a newer one, or find its source detached by a pane
  GET ([`research/01-morph.md`](research/01-morph.md) § 3). The fold posts, sent today from
  `document.body`, are sent from their section instead, so they queue too and a redraw always
  reads a fold already stored; the `htmx:confirm` hold that waited for them (cairn.js l. 414–419)
  goes.
- **`cairn.js`** (about 35 lines):
  - `Idiomorph.defaults.ignoreActiveValue = true`: the focused field keeps its typed text and
    caret (R2).
  - `Cairn-List` on every request, in the existing `htmx:configRequest` handler; and in
    `htmx:beforeSwap`, a redraw whose echoed `Cairn-List` is no longer the page's
    `data-list-url` is dropped: the person has gone elsewhere (the sidebar, the palette) while it
    was in flight, and it must not morph the old list back in.
  - The dialog-close handler keyed on a swap into `#view` (l. 161) also matches `#main`.
  - The morph leaves alone what a person is in the middle of: an open popover (which then reloads
    its choices, as opening it does, so a multi select's picker stays open and shows the toggle),
    and a form in which a field differs from what was drawn (`value !== defaultValue`: the notes
    editor, a comment draft, a comment being edited). One `beforeNodeMorphed` callback.
  - After a merge settles: the keyboard selection (`.is-selected`, which the morph syncs away),
    the pane handle's `aria-valuenow` and My Tasks' folds (kept in the browser, re-applied by the
    code that applies them on a load) are put back; a row title committed with Enter
    (`data-enter-blurs`, which blurs it) is focused again if it is still on the page, so focus
    follows a re-sorted row (R4).
  - A redraw that lands while a row is dragged (`Sortable.dragged`) is held, and applied at the
    drop unless the drop sent a move (whose own answer is a newer redraw). Held answers replay
    through `htmx.swap` with `contextElement: document.body`, or htmx falls back to `outerHTML`.
- **Deleted from `cairn.js`:** `recount` and its two callers (the server draws every lane's count
  and leaves out empty lanes on the move's redraw), the refetch after a drop on an empty grouped
  section (`data-lane-any`: the move's answer is that refetch), and the fold hold.

### Compressed answers (`src/cairn/web/__init__.py`, GOAL Q5)

`create_app` gives the app Litestar's own compression: `CompressionConfig(backend="gzip",
gzip_compress_level=6, exclude=[…])`, so every HTML and JSON answer over 500 bytes goes out
gzipped when the client accepts it, the redraw included (~750 KB → ~31 KB at R7's workload).
Excluded by path, since the middleware compresses streamed bodies too: an attachment's bytes
(`^/a/\d+/file$`, `^/api/v1/attachments/\d+/file$`, served as they are under § Invariants 6) and
`/mcp` (FastMCP's mounted app, left as it answers). Nothing in the app streams events, and
backups have no download route. `docs/deploy.md` says the app compresses its pages itself.
Contract and paths: [`research/05-compression.md`](research/05-compression.md). The maintainer
signed off on this change to a high-blast-radius path at the plan sign-off.

### What a person sees

The list, its head and its columns are drawn whole on every change, so anything the change
moves shows at once: a parent's count and chevron, a branch's rows, a lane's count, a sorted
row's place, and a column's width (`fields.widths`, from `list-wide-columns`, is computed per
render, so a new option, team or person that widens its column shows on the next redraw, by
construction). With "Show completed" off a ticked row leaves (R3); under a sort an edited or added
row takes its sorted place (R4). Focus, typed text, caret, scroll down and sideways, the pane and
its scroll, an open picker, an unsent draft and a drag survive the merge (R2).

### Design fit

- **Seam:** the page drawers a load already calls (`project_page`, `mine_page`, and the team and
  person routes' bodies), and `views.current_list`, which already answered the view and column
  changes with the list as the page shows it.
- **Adds:** one rule: *a change to a task answers with the page, drawn as a load draws it, and
  the page morphs it in*. One function (`redraw`), one layout (`redraw.html`), one vendored
  script.
- **Cost:** about +105 / −370 production lines under `src/` (vendored script excluded), net about
  −265: `redraw` ~35, team and person drawers ~8, layouts and handle ~8, assets and base ~4,
  `cairn.js` ~35, marks and resets ~10, compression ~8; deletions per [`02-inventory`](research/02-inventory.md)
  § 2 plus `recount` (~12) and the fold hold (~6).
- **Case analyses:** `_around`'s grid (event × origin × page × ownership × open rows) is deleted,
  not grown. `redraw` dispatches on the list URL's path to its page's drawer, four entries, plus
  "no list: the pane alone"; the alternative that removes even that dispatch (the page refetches
  its own list URL and pane URL) was rejected on cost and on the pane swap's failure modes (§ 3,
  deviation row).
- **Deleted:** `_around`, `is_drawn`, `_changed`, `_pane_after`, `row_context`, `settle_rows`,
  `_pane_shows`, `COUNTED`, `CROSSING`, `CHANGED`; `db/tasks.py`'s `IS_MINE`, `ancestors`,
  `is_mine`; `fields._value_changed` and its `in_list`; `projects.columns_context`;
  `views.current_list`; `tasks/changed.html`, `tasks/oob.html`, `fields/changed.html`, the task
  lines of `attachments/changed.html`; the out-of-band flags `oob` (task row, done button, title,
  team field, assignee note), `branch_oob`, `sub_oob`, `value_oob`, `oob_history`; request values
  no handler reads any more (`from`, and `p`/`mine` where only the routing read them);
  `add_to_inbox`'s hidden `completed` and `focus_quick_add`; `recount`, the lane-any refetch and
  the fold hold in `cairn.js`.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `redraw` answers every change in R1's list; `tests/test_redraw.py` walks each change on 8 page setups (three list kinds and the person's page; completed on/off, sorted, grouped, subtask rows open, pane open) and compares the answer's view and pane with fresh htmx loads of the list URL and the pane URL |
| R2 | one `#main` morph; `ignoreActiveValue`; `hx-sync`; re-applied selection and folds; open popovers and unsent forms left alone; mid-drag redraws held to the drop; late redraws for a list no longer on screen dropped; smoke step 19 at 1440 and 375 px |
| R3 | "Show completed" only from the list's URL; `current_list`'s forcing rule deleted; R1's walk ticks with completed off |
| R4 | the drawers sort; the morph moves the focused row's node; Enter-committed titles refocused; step 19 under a sort (adds: § 5, Q1) |
| R5 | the smoke's shared watcher fails every step on any `console.error` or uncaught error but the refusals the step names, and on a lost `#view`; step 19's sentinel catches a silent fallback swap; step 19 walks the five Problem cases |
| R6 | the deletions above; `verify/gone.sh` and `verify/lines.sh`; § Invariants 8's new rule |
| R7 | `test_a_redraw_spends_the_same_statements_for_20_rows_and_200` per page; gzip compression of answers (Q5); `tests/bench/redraw.py` measured on base and head, raw and compressed, both in the PR |

## 3. Invariant gate (AGENTS.md constitution check)

Walked from the GOAL before research and again against this draft. Touched: § 1, § 2, § 4, § 6,
§ 7, § 8, § 9, § Conventions. One path on the high-blast-radius list is touched, by the
sign-off's ruling (GOAL Q5): `src/cairn/web/__init__.py`, for the compression config alone; the
redraw's headers are set in `redraw`, not in `web/http.py`. Trigger 2 fired with that ruling, and
its research is [`research/05-compression.md`](research/05-compression.md). Trigger 3 fires: R5's smoke gate, R1's equivalence test and the line and name gates are
gate-shaped deliverables, so the adversarial review ran (§ 4).

- **§ 1 Visibility** — the list URL comes from the client, so it is checked like a load: a
  project, team or person the viewer can't see is a 404 before anything is drawn; the pane's
  task must pass `can_see_task`; the drawers read through the visibility rule as their loads do.
- **§ 2 Editing** — every route keeps its `editing.require` before its write; the drawers settle
  their rows' answers before rendering (`http.settle`), in statements that don't grow with rows
  (R7's test holds it). The pane still reads its rights while rendering (the recorded known
  limitation, unchanged). The route walk in `tests/test_editing.py` checks refusals only, so no
  allow-list changes.
- **§ 4 Auth** (`web/__init__.py`) — the compression config is one more `Litestar(…)` argument;
  the auth, CSRF, session renewal and exception handlers are untouched, and compression runs on
  the answers they produce.
- **§ 6 Attachments** — only the answer of the task-side routes changes; streaming, the size cap,
  the visibility check and the bytes are untouched, and the byte routes are excluded from
  compression, so they go out exactly as served today.
- **§ 7 The MCP** — `/mcp` is excluded from compression; the key check and FastMCP's answers are
  as they were.
- **§ 8 The interface** — every URL still loads by itself: no route is added, and the redraw is
  the same drawers a load uses. Built for every width: the morph keeps the phone's sheet and the
  375 px layout (step 19 checks it). The service worker precaches `SHELL` by `VERSION`; the new
  script joins `SHELL`. Vendored only, its version in its URL in `assets.py`. § 8 gains the rule
  (R6): a change to a task answers with the page, through the code that draws it on a load; no
  route picks rows.
- **§ 9 Tests** — the goldens that change are rewritten in a commit of their own, per phase; the
  smoke's new step binds 127.0.0.1:8799; made-up people only.
- **§ Conventions** — the README's vendored-licences line, AGENTS.md's vendored-version sentence
  (`HTMX`, `SORTABLE`, now `IDIOMORPH`) and `docs/architecture.md` (the `_around` paragraph, the
  static files) change in the commit that changes them; no spec ids in source.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `redraw` dispatches on the list URL's path (four drawers, and "no list: the pane alone") | The server must draw the page the person is looking at, and R6 has the page's URL decide it. The location bar can't: with a pane open it reads `/t/<id>`, whose load forces "Show completed" for a completed task (against R3) and draws a team's or person's page as another list (§ 5, Q2) | The page refetching its own list URL and pane URL (the GOAL's fallback) needs no dispatch but costs two more requests and round trips for the same bytes ([04](research/04-cost.md)), and the list GET's fragment layout empties the pane unless the pane is swapped out of band, which htmx 2.0.11 can't morph safely ([01](research/01-morph.md) § 1) |
| R1's comparison strips three answer-only marks (`is-open`, `is-fresh`, `just-done`) | They name the task the person just acted on or opened, for motion and highlight; a load of the bare list URL has no such task | Dropping the marks from the answer loses the tick's bloom and the new row's flash, and `is-open` would flicker off until `markCurrent` re-applies it after settle ([01](research/01-morph.md) § 2). The normaliser strips only those three class tokens, and the test asserts each sits on its one task (`just-done`, `is-fresh` on the acted-on task, `is-open` on the pane's), so a stray row can't hide behind them |
| A redraw arriving mid-drag is held until the drop; one arriving after the person navigated away is dropped | The morph during a drag strips Sortable's classes and jumps the placeholder; a late redraw would morph the old list into a new page | Applying every redraw at once: measured to disturb the drag ([01](research/01-morph.md) § 2) and to overwrite navigation (adversarial review, § 7). Both rules key on the page's own state (a drag in progress; the list URL on screen), not on what the server chose |

## 4. Rabbit holes (resolved)

- **Answer the page, or have the page refetch?** → The answer carries the page: ~35 ms and
  ~750 KB (~30 KB gzipped) at R7's workload, the same as a refetch's work with two fewer round
  trips ([`research/04-cost.md`](research/04-cost.md)). Statements of a list load are flat (17 at
  20, 200 and 300 rows).
- **Can a morph keep R2's state?** → Yes, with `ignoreActiveValue` and one swap into `#main`;
  measured in Chromium at 1280 and 375 px on a prototype
  ([`research/01-morph.md`](research/01-morph.md), [`research/prototype.patch`](research/prototype.patch)).
  The out-of-band pane morph was the trap: a colon in `hx-swap-oob` is a selector, and an outer
  morph that detaches the request's source silently replaces `#view`.
- **Races** → `hx-sync="#main:queue all"` removed the slow-write race the probe found; redraws
  push no URL (the row's inherited `hx-push-url`, pre-existing).
- **What is deleted, exactly** → [`research/02-inventory.md`](research/02-inventory.md): 14
  change routes, ~355 lines, the tests and 25 goldens that pin today's answers.
- **How R1 and R5 are proved without lying** → [`research/03-tests.md`](research/03-tests.md):
  htmx GETs are byte-stable, so the oracle is the list URL's and the pane URL's htmx GETs; all
  five Problem cases reproduce on base as answers with a target the page doesn't draw; htmx
  logs every error through `console.error`.
- **Adversarial review** (trigger 3) → see § 7.

## 5. Risks & open questions

- **Q1 — resolved at the sign-off as GOAL Q3** (the add row keeps focus; the new row flashes at
  its sorted place). As asked: **R4's "focus follows it" for a task added from a section's add
  row.** The morph keeps focus where it is, so an edited row's title, committed with Enter, is
  focused again at the row's sorted place. After an add, focus is in the add row, and today it
  stays there, ready for the next task. Following the new row instead means focusing its title
  wherever it sorts, which ends quick entry under a sort (and, done in both orders, in manual order
  too). **Recommendation:** the add row keeps focus; the new row flashes (`is-fresh`) at its
  sorted place. If the literal reading stands, it costs ~4 lines in P2 (`added` read back after
  settle, its title focused under a sort). This plan builds the recommendation. **Review grades
  against the GOAL as worded, so the answer must be recorded in the GOAL as a clarification of R4
  at this sign-off, before P1 builds;** if the literal reading stands, P2 adds the ~4 lines.
- **Q2 — resolved at the sign-off as GOAL Q4** (accepted). As asked: **"the page's URL" in R1
  and R6** is read as the list's own URL
  (`data-list-url`) plus the open pane's task, not the location bar. With a pane open the bar reads
  `/t/<id>`, and a reload of it forces "Show completed" when the task is completed (R3 says the
  row leaves), draws the task's first home rather than the project on screen, and draws My Tasks
  for a pane opened from a team's or person's page. **Recommendation:** accept the reading and
  record it in the GOAL at sign-off; R1's test compares against the list URL's and the pane URL's
  loads.
- **Size per tick.** ~750 KB of HTML per change at 300 rows, ~31 KB gzipped; taken by the
  maintainer with compression (GOAL Q5). The PR states base and head, raw and compressed. Making
  it smaller otherwise stays a non-goal.
- **The browser's side is unmeasured:** parsing and morphing 310 rows per tick. Step 19 prints
  the merge time at its largest list so the PR can state it beside R7's numbers.
- **The rebase onto `list-wide-columns`.** Build rebases onto `main` after it lands. Files both
  touch: `components/field_value.html` (an adjacent-line conflict at its doc comment, l. 6–8),
  `projects/list.html` (the `.list` tag), `components/task_row.html` (its `.list__task` wrapper
  beside this cycle's `oob` and `is-fresh` edits), `routes/projects.py` (its `widths` in
  `list_context`, beside the deleted `columns_context`), `tests/browser/sorting.py` and
  `smoke.py` (its step 18 on 8798 beside step 19 on 8799), and the goldens, which are regenerated
  after the rebase, never merged by hand. Its `tests/browser/columns.py` gets the console watcher
  with every other module. R7's numbers are measured after the rebase.
- **Browsers without `moveBefore`** were emulated in the probe, not run; focus followed the
  re-sorted row there too.
- **`defaultValue` after a commit**: under `ignoreActiveValue` a focused field's `defaultValue`
  keeps its pre-commit value, so a later refusal's reset (cairn.js l. 281) would restore an older
  title. Accepted; rare (a refusal right after a successful commit of the same field).

## 6. Verification strategy

- **R1** — `tests/test_redraw.py`: eight page setups (a project's list plain with a pane on a
  top-level task; completed on with two parents open and a pane on a subtask; sorted by due date
  with parents open; grouped by a field with a pane; My Tasks with completed off and a pane, and
  with completed on; a team's page with a pane; a person's page), each walking the changes in R1's
  list in order (rename, set a value, toggle a multi select, complete, reopen, add a task, add a
  subtask from the list and from the pane, move where the list drags, add and remove a home,
  attach a file, trash, restore, restore a value from history), plus a ninth setup with a task
  opened over a page that has no list (the pane alone; and 204 with no pane). **The test never
  writes the page's identity by hand:** `Cairn-List` is read from the `data-list-url` the
  setup's own load drew, `HX-Current-URL` is the URL the setup navigated to, and each request's
  body carries the `hx-vals` of the drawn control and its ancestors, as htmx would send them.
  After each step: the answer's `#view` and `#pane` equal fresh htmx GETs of the list URL the
  setup navigated to and of the pane URL (normalised as `test_row_html.normalise` does, then
  three class tokens stripped: `just-done` and `is-fresh`, each asserted present on the acted-on
  task only, and `is-open`, asserted on the pane's task only); the answer contains no
  `hx-swap-oob` at all; the headers are the redraw's. Where a change can be made from two places
  (a row and the pane, a subtask line and the subtask's own pane), both answers are equal: the
  answer is blind to where it came from (R6, behaviourally). On base every step fails (answers
  are pieces); the five Problem cases also fail the "every swap target is drawn" assertion, which
  the walk keeps as a guard. A last test holds every template carrying `data-list-url` to a
  drawer.
- **R3, R4** — inside the walk (ticks with completed off; edits under the sort).
- **R7** — `test_a_redraw_spends_the_same_statements_for_20_rows_and_200[project|team|mine|person]`
  on the counter of `tests/test_row_rights.py`, measured through the tick's POST (not only a GET);
  in the project case the growth includes opened parents with subtask rows and a grouped lane, so
  a statement per open parent or per lane shows; the number of projects is held.
  `uv run python -m tests.bench.redraw` on the base (a worktree of the rebased base) and the head.
- **R2, R5** — the smoke: one watcher in the shared harness, attached to every browser context
  (so the second people's pages are watched too), fails a step on **any** `console.error` and
  any uncaught error, except the refusals that step causes on purpose, which it names around the
  action that causes them (`Response Status Error Code 400|403|413`, step 10's offline
  `sendError`); this catches htmx's swap and target errors, a failed answer (`… Error Code 500`)
  and an exception in the morph extension, which htmx logs before falling back. After each step,
  `#main > #view` must exist. Step 19 (`tests/browser/redraw.py`, port 8799) also sets a sentinel
  property on `#view` before each change and asserts it after, so a fallback swap that replaced
  the view instead of morphing it (a missing extension logs nothing) fails; walks the five
  Problem cases through the UI; compares the page with a reload **of the URL the step itself
  navigated to** after each change; and checks R2 at 1440 and 375 px, each check printing its
  precondition before its verdict: focus, text and caret across a held answer; scroll down and
  sideways; the pane and its scroll; an unsent notes draft across a list tick; a drag with a
  redraw landing mid-drag, both dropped elsewhere and dropped back in place; the slow-write race;
  navigation during a slow write (the late redraw must not land). One width runs its focus and
  sort checks with `Element.prototype.moveBefore` deleted (the browsers without it).
- **Compression** — `tests/test_compression.py`: an htmx list GET with `Accept-Encoding: gzip`
  answers `Content-Encoding: gzip` and `Vary: Accept-Encoding`, decoding to the same body as
  without; an attachment's bytes and `/mcp` carry no `Content-Encoding`. The existing suite runs
  through httpx, which asks for gzip and decodes, so it exercises the middleware everywhere.
- **R6** — `verify/gone.sh` reads the index: no name of the routing under `src/`; `hx-swap-oob`
  only in the files allowed to keep it (vendored htmx, the admin tables, API keys, an attachment's
  rename, a project's clip, the fragment layout); no route reads `from`, `mine` or `p`, nor
  `completed` outside the person's-view routes, and only `routes/tasks.py` reads
  `HX-Current-URL`; the three answer templates gone. `verify/lines.sh`: net production lines
  under `src/` since the base at most zero, the three vendored scripts excluded by exact path.
  Both run from the repo root wherever they are called, and a bad base or a git error is red.
  R1's walk carries the behavioural half (no `hx-swap-oob` in any answer; origin-blind answers).

**What no gate sees (a human checks, in P3's body):** the morph's look in a real browser at
desktop and phone width (no flicker of the open row, the tick's bloom, the new row's flash, the
picker staying open), and the feel of a 300-row list ticking; Safari, which the smoke doesn't run.

## 7. Adversarial review

A fresh reviewer read the GOAL, the drafted design and the drafted gates (not the research) and
attacked them for inputs the gates pass while the thing is broken. Seventeen findings, all folded:

- **Late answers.** A redraw in flight when the person navigates (sidebar, palette: outside
  `#main`, so outside `hx-sync`) morphed the old list into the new page → the answer echoes
  `Cairn-List`, and a redraw for a list no longer on screen is dropped (§ 2).
- **The fold hold could never fire** under retargeting (its check reads the control's own
  target) → folds are sent from inside `#main`, queue behind writes, and the hold is deleted.
- **"Drop the redraw mid-drag" lost it** when the drag sent no move (dropped in place, Esc) →
  held and applied at the drop unless a move was sent; step 19 drops in place too.
- **Unsaved pane work** (the notes editor, comment drafts) would be redrawn away, and no gate saw
  it → the morph leaves alone a form whose fields differ from what was drawn; step 19 checks it.
- **A morph can fail silently** (an exception in the extension; a missing extension) and the
  drafted console filter missed both, and failed answers → the watcher fails on every
  `console.error` except refusals a step names; a sentinel on `#view`; watched per context.
- **R1's oracle was built from the test's own hand-written headers** → `Cairn-List` and bodies
  come from the drawn page; reloads use the URL the step navigated to; origin-blindness asserted.
- **404 after a committed write; an unknown list path** → the pane alone; a path with no drawer
  raises, and a test maps every `data-list-url` to a drawer; 204 with no list and no pane.
- **R7's statement test couldn't see subtask growth** → grows open parents and lanes, through the
  POST.
- **Both gate scripts passed vacuously** run from `verify/` (relative pathspecs), on a bad base
  (the pipe's status was awk's), and on a `git grep` error → both `cd` to the top level, verify
  the base, and treat a git error as red; re-dry-run on base: `gone.sh` red (from the subdir too),
  `lines.sh` `+0 -0 ok` at the base, red (`+644`) against an older base, red on a bad base.
- **`gone.sh` was an incomplete name list** → it adds the missing names, allows `hx-swap-oob`
  only in named files, and bans the origin reads (`from`, `mine`, `p`, `completed`,
  `HX-Current-URL`) behaviourally; R1's walk asserts no answer carries `hx-swap-oob`.
- **`lines.sh` excluded any `*.min.js`** → the three vendored files by exact path.
- **R4's add-row focus** → Q1 must be recorded in the GOAL before build (§ 5).
- Lesser: My Tasks' browser-kept folds re-applied after a merge; the pane-only branch gets a
  setup; `is-open` asserted on the pane's task, not the acted-on one; a run without `moveBefore`;
  `<title>` drawn by the redraw.

Not folded: a code-only line count beside `lines.sh`'s total (docstrings and comments are
production lines; the gate measures what R6 names).

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
