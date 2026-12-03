---
slug: list-region-refresh
title: Answer an edit by redrawing the list and morphing it in, not by routing rows by hand
kind: refactor
appetite: big
status: in_review
branch: refactor/list-region-refresh
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: One redraw, merged by a morph, for ticks and edits
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R7
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_redraw.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P2
  name: Every task change answers the page; the routing goes
  status: done
  satisfies:
  - R1
  - R3
  - R4
  - R6
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && sh spec/list-region-refresh/verify/gone.sh && sh spec/list-region-refresh/verify/lines.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_redraw.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P3
  name: The smoke fails on swap errors, and step 19 walks the merge
  status: done
  satisfies:
  - R2
  - R4
  - R5
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && grep -q ''REDRAW_PORT = 8799'' tests/browser/smoke.py && test -f tests/bench/redraw.py && test -f spec/list-region-refresh/MEASURED.md && uv run pytest tests/test_compression.py && sh spec/list-region-refresh/verify/gone.sh && sh spec/list-region-refresh/verify/lines.sh && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.redraw && uv run pytest && uv run python -m tests.browser.smoke'
- id: P4
  name: Compressed answers, the redraw measured, and the ledger
  status: done
  satisfies:
  - R6
  - R7
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && test -f tests/bench/redraw.py && test -f spec/list-region-refresh/MEASURED.md && uv run pytest tests/test_compression.py && sh spec/list-region-refresh/verify/gone.sh && sh spec/list-region-refresh/verify/lines.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke'
review:
  last_reviewed_commit: d9c07c4262074a70ab7f8b7c241de918c899d4e8
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Answer an edit by redrawing the list and morphing it in, not by routing rows by hand

The **context engine and finite-state machine** for building this refactor. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/list-region-refresh/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs, and
  [`research/prototype.patch`](research/prototype.patch) (the morph probe).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- **Before P1: rebase onto `main`** once `list-wide-columns` has landed there (PLAN § 5 names the
  files both touch). Regenerate goldens after the rebase; never merge them by hand.
- Goldens (`tests/golden/rows/`) that change on purpose are rewritten with
  `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py` in a commit of their own (AGENTS.md
  § Invariants 9), just before the phase commit; its body says what changed in them.
- The gates under `verify/` read the index: stage the phase by path (code-build Step 6) before
  running `verify:`. Their base is `GATE_BASE`, else `git merge-base HEAD origin/main`.
- The smoke binds 127.0.0.1:8791–8799 (8798 is `list-wide-columns`' step 18, 8799 this cycle's
  step 19) and runs under the shared lock with the other cycles.
- No spec ids (R#, P#, Q#) in `src/` or `tests/`.

---

## Phase P1 — One redraw, merged by a morph, for ticks and edits
**Satisfies:** R1, R2, R3, R4, R7 (in part: ticks and edits; P2 completes R1, P3 R2's checks) ·
**Depends on:** —
**Goal:** ticking, unticking or editing a task from any list page or its pane answers with the
page, drawn by the code that draws it on a load, morphed into `#main`; the view and column routes
share the same function.

- [x] Vendor idiomorph 0.8.0's htmx build as `src/cairn/web/static/js/idiomorph-ext.min.js`
      (`https://unpkg.com/idiomorph@0.8.0/dist/idiomorph-ext.min.js`, sha256 starting `5811b9a7`,
      0BSD). `assets.IDIOMORPH = "/static/js/idiomorph-ext.min.js?v=0.8.0"`, in `SHELL`; its
      script tag after htmx in `base.html`; `hx-ext="morph"` on `<body>`. README's vendored
      licences line and AGENTS.md § Conventions' vendored-version sentence name it.
- [x] `components/pane_handle.html` (moved out of `layouts/app.html`); `layouts/redraw.html`
      draws `<title>`, the view section with the main block, the handle and the pane aside with
      the pane block, exactly as `app.html`'s `<main>` does; `app.html`'s `<main>` gains
      `hx-sync="#main:queue all"`.
- [x] `routes/teams.py` and `routes/people.py`: split `team_page(request, conn, team_id, **extra)`
      and `person_page(request, conn, person_id, **extra)` out of their GET routes, as
      `mine_page` is. `teams/team.html` and `people/person.html` draw `task_detail.html` in their
      pane block when `detail` is set. Rename the person page's `teams` key (the pane's context
      sets `teams` too).
- [x] `routes/tasks.py` → `redraw(request, conn, **marks)` per PLAN § 2: the list from
      `Cairn-List`, "Show completed" from its query only, the pane from `HX-Current-URL`'s
      `/t/<id>` if visible (`back`, `mine`, `open_id`), `page()` with `layouts/redraw.html`
      (which draws `<title>`), headers `HX-Retarget: #main`, `HX-Reswap: morph:innerHTML`,
      `HX-Push-Url: false` and `Cairn-List` echoing the list drawn. No list, or a list the viewer
      can no longer see → the pane alone into `#pane` (never a 404 after the write); no list and
      no pane → 204; a list path with no drawer raises.
- [x] `update_task` and `complete_task` return `redraw(…)` (`just_done=` the task id;
      `components/check.html` compares it with the tick's id). `_changed` goes.
- [x] `views.current_list` goes; `routes/views.py` and `routes/fields.py` call `redraw`.
- [x] `cairn.js` per PLAN § 2 → The merge: `Cairn-List` in the existing `htmx:configRequest`
      handler; `htmx:beforeSwap` drops a redraw whose echoed `Cairn-List` is no longer the page's
      `data-list-url`; `Idiomorph.defaults.ignoreActiveValue = true`; the dialog-close handler
      (l. 161) matches a swap into `#main` too; fold posts sent from their section (so
      `hx-sync` queues them) and the `htmx:confirm` fold hold (l. 414–419) deleted; one
      `beforeNodeMorphed` callback leaves alone an open popover (which then reloads its choices)
      and a form whose field differs from its `defaultValue`; after a merge settles, put back
      `.is-selected`, the handle's `aria-valuenow` and My Tasks' browser-kept folds, and refocus
      a row title committed with Enter if it is still on the page; a redraw landing while
      `Sortable.dragged` is set is held and applied at the drop unless the drop sent a move
      (replayed through `htmx.swap` with `contextElement: document.body`).
- [x] `tests/test_redraw.py` per PLAN § 6: the page's identity read from what the setup drew
      (`Cairn-List` from its `data-list-url`, `HX-Current-URL` the URL it navigated to, bodies
      with the drawn control's and its ancestors' `hx-vals`); the oracle (fresh htmx GETs of
      that list URL and of the pane URL); the normaliser (`test_row_html.normalise`, then
      `just-done` and `is-fresh` stripped and asserted on the acted-on task only, `is-open` on
      the pane's task only); no `hx-swap-oob` in any answer; every swap target drawn; the
      redraw's headers; origin-blindness where a change has two places. The eight page setups
      plus the no-list setup, walking rename (row and pane), complete and reopen (row, pane,
      subtask line), with "Show completed" off and a tick (R3) and an edit under the sort (R4).
      A test that every template carrying `data-list-url` maps to a drawer.
      `test_a_redraw_spends_the_same_statements_for_20_rows_and_200[project|team|mine|person]`
      (R7) through the tick's POST, the project case growing open parents' subtask rows and a
      grouped lane, the project count held.
- [x] Update or delete the tests that pin a tick's or an edit's old answer (`test_projects`,
      `test_teams`, `test_fields`, `test_list_view` `REDRAWS`, `test_subtask_rows`' tick cases,
      `test_row_html` `CASES` for `complete-*`/`update-pane*`, which also send `Cairn-List`);
      goldens rewritten in their own commit.
- **Amended in build (2026-12-02):**
  - `ignoreActiveValue` is not used: idiomorph also leaves the focused element's children
    unmorphed under it, so a sort header just clicked kept its old arrow (smoke step 14). One
    `beforeAttributeUpdated` callback refuses a `value` update on the focused element instead.
  - The open-popover rule covers pickers (a `.pop` with `hx-get`, whose choices reload). A menu
    drawn with the page (`.pop--menu`: the view's, a column's) closes on its choice, as a single
    select's picker does, and is morphed like the rest (smoke step 15: it stayed open).
  - Sortables are remade on every `htmx:load`: the morph keeps the lists' nodes, so a list that
    stopped dragging (sorted) kept its Sortable (smoke step 14).
  - idiomorph-ext 0.8.0's `isInlineSwap` answers true for any non-morph style, so an out-of-band
    `innerHTML` landed as the element itself inside its target (the empty pane opened, smoke
    step 3). `layouts/fragment.html` sends the pane whole (`hx-swap-oob="true"`), as
    `layouts/app.html` draws it. The `beforeend` out-of-band swaps P2 deletes are the only other
    such styles.
  - R1's sorted setup sorts by title, not due date, so the walk's rename moves the row (R4).
  - Smoke steps 14 and 16 expected a ticked row to stay drawn; with "Show completed" off it
    leaves (R3), and they now say so.
- **Verify:** the frontmatter's `verify:` (spec-id scan, ruff, `tests/test_redraw.py`, the
  suite, the smoke).
- **Touches:** `src/cairn/web/routes/{tasks,views,fields,teams,people}.py`, `assets.py`,
  `templates/{base,layouts/app,layouts/redraw,components/pane_handle,components/check,teams/team,people/person}.html`,
  `static/js/cairn.js`, `static/js/idiomorph-ext.min.js`, `README.md`, `AGENTS.md`,
  `docs/architecture.md`, `tests/`.

## Phase P2 — Every task change answers the page; the routing goes
**Satisfies:** R1, R3, R4, R6 · **Depends on:** P1
**Goal:** every change in R1's list answers `redraw`, and everything that guessed what the page
draws is deleted; the codebase is smaller than at the base.

- [x] Return `redraw(…)` from `add_task` (`added=` the new id; `task_row.html` marks
      `is-fresh` when `added == task.id`, My Tasks' `fresh` with-clause goes), `add_subtask`,
      `trash_task`, `restore_task`, `move_task`, `add_home`, `remove_home` (its last-home refusal
      keeps its pane answer), `restore_value`, `fields.set_value`, `fields.toggle_option`, the
      task side of `routes/attachments.py` (§ Invariants 6: its answer only), and
      `mine.add_to_inbox` (its form resets after the request like the section add rows; its
      hidden `completed` and `focus_quick_add` go).
- [x] Delete per PLAN § 2 → Deleted: `_around`, `is_drawn`, `_pane_after`, `row_context`,
      `settle_rows`, `_pane_shows`, `COUNTED`, `CROSSING`, `CHANGED`; `db/tasks.py`'s `IS_MINE`,
      `ancestors`, `is_mine`; `fields._value_changed`; `projects.columns_context`;
      `tasks/changed.html`, `tasks/oob.html`, `fields/changed.html`, the task lines of
      `attachments/changed.html`; the flags `oob` (task row, done button, title, team field,
      assignee note), `branch_oob`, `sub_oob`, `value_oob`, `oob_history`; request values no
      handler reads any more (`git grep` each of `"from"`, `"p"`, `"mine"` reads before removing
      its `hx-vals`); `cairn.js`' `recount` and its callers, and the lane-any refetch after a drop.
- [x] Docs in the same commit: `routes/tasks.py`, `routes/views.py`, `routes/fields.py`
      docstrings; `docs/architecture.md`'s `_around` paragraph rewritten to the rule;
      AGENTS.md § Invariants 8 gains: *a change to a task answers with the page, drawn by the
      code that draws it on a load (`routes/tasks.py` → `redraw`) and morphed in; no route
      chooses what to draw from where the change came from, which page asked, who owns the task
      or "Show completed"*.
- [x] `tests/test_redraw.py`'s walk covers every change in R1's list (PLAN § 6), on all eight
      setups. The out-of-band tests in `test_subtask_rows.py` and the oob assertions elsewhere go
      (R1's walk replaces them); goldens rewritten in their own commit, the answer goldens cut to
      a few if they only repeat the walk.
- **Amended in build (2026-12-02):**
  - `mine.add_to_inbox` moved into `routes/tasks.py`: answering `redraw` from `routes/mine.py`
    would import `routes/tasks.py`, which imports `mine_page` from it.
  - `remove_home`'s last-home refusal answers with the page redrawn, its note in the pane's
    homes (`homes_note`), not with the pane alone: one answer shape.
  - Only `from` leaves the `hx-vals`. The list's `p` and the pane's `p` and `mine` stay:
    `task_view`'s GET reads them, so a pane opened from inside the list or the pane keeps the
    list it returns to (R1's walk, "rename a pane in My Tasks"). No change route reads them.
  - The link form, like the quick-add and the add rows, resets after a successful request: its
    answer is the page, so nothing else clears what was typed.
  - `redraw` reads the ids in `Cairn-List` and the page's URL with `fields.parse_id`: digits
    no id can be ("²", 5000 digits, 2^63) name no list and answer as a list the viewer can't
    see (the pane alone), where `\d` and `int()` raised (`test_team_field`'s hint case).
  - The answer goldens are cut from 26 to 7 (a task added, a tick beside the pane, a tick in My
    Tasks, a home removed with the pane open, the chevron's branch, a subtask added under an
    open row, a subtask ticked with its parent's pane open); the walk holds every other answer
    to a fresh load. `remove-home-mine.ivy` now opens the pane and checks it is view-only: My
    Tasks never drew that row.
  - The walk's world (`teds`) shows a multi select, Tags, on the Conference, so the toggle is
    walked from a row and from the pane; the home it adds is the first the pane's picker
    offers. `wanted()` lists the changes each setup's page offers, and the walk fails on one it
    didn't make. Problem cases 4 and 5 join the routing-sent-to-nowhere test; that test and the
    walk are red on P1's tree for every change P2 moved (`.local/` evidence, not committed).
- **Verify:** the frontmatter's `verify:`. `verify/gone.sh` greps the index for the routing's
  names (`_around`, `is_drawn`, `branch_oob`, `in_list`, `tasks/oob.html`, `oob_row`,
  `oob_parent…`, `oob_kid…`, `oob_sub…`, `oob_remove`) and for `oob` in `task_row.html`,
  `task_branch.html` and `subtask.html`, and requires `tasks/oob.html` out of the index;
  `verify/lines.sh` requires net production lines under `src/` since the base ≤ 0, `*.min.js`
  excluded.
- **Touches:** `src/cairn/web/routes/{tasks,fields,attachments,mine,projects,views}.py`,
  `src/cairn/db/tasks.py`, `templates/` (the deleted three, `components/*`, `mine/list.html`,
  `attachments/changed.html`), `static/js/cairn.js`, `AGENTS.md`, `docs/architecture.md`,
  `tests/`.

## Phase P3 — The smoke fails on swap errors, and step 19 walks the merge
**Satisfies:** R2, R4, R5 · **Depends on:** P2
**Goal:** every step of the smoke fails on an htmx swap or target error; a new step walks the
GOAL's five Problem cases and R2's preserved state at desktop and phone width.

- [x] One watcher in the shared harness (`tests/browser/step10.py`), written once:
      `watch(browser)` wraps `browser.new_context` so every context (the second people's too)
      records every `console` message of type `error` and every uncaught error, except those a
      step names around the action that causes them on purpose (`expect_refusal(…)`:
      `Response Status Error Code 400|403|413`, step 10's offline `sendError`).
      `smoke.main()` calls it once and turns a step's PASS into FAIL when the list is non-empty
      (then clears it); every module's own `main()` (step10, sorting, grouping, subtasks,
      palette, columns, redraw) calls it too. After each step, `#main > #view` must exist on the
      step's pages. Run the smoke once with only the watcher first: an old step that already
      logs one is fixed or named in this phase, never allowed silently.
- [x] `tests/browser/redraw.py`, step 19, `REDRAW_PORT = 8799` in `smoke.py`, its docstring line:
      seed on `step10.seed`; after each action compare the page's rows (ids, order, `is-done`,
      counts, chevrons) with a reload of `data-list-url` in a second page; walk the five Problem
      cases through the UI; at 1440 and 375 px: hold a tick's answer (`page.route`), type in
      another field, release, assert focus, value and caret; scroll down and sideways and tick
      near the bottom; pane open and scrolled across a list tick; a notes draft typed and unsent
      across a list tick; a drag with a held redraw released mid-drag, then dropped elsewhere,
      and again dropped back in place, each order equal to a reload's; a pane title committed by
      opening another row with the write slowed (the race); a sidebar navigation during a slowed
      write (the late redraw must not land); under a sort, a title edited with Enter keeps focus
      at its new place; ticking and renaming a row leave the address bar on the list (the
      redraw's `HX-Push-Url: false`; `issues/row-controls-push-url.md` is resolved by it, which
      the foreman rules on at landing); one width's focus and sort checks rerun with
      `Element.prototype.moveBefore` deleted (`add_init_script`). Before each change a sentinel
      property is set on `#view` and asserted after (a fallback swap replaces the node). Reloads
      load the URL the step navigated to, never one read back from the DOM. Print the merge time
      at the step's largest list. Prove first that a held route can be released later from sync
      Playwright; each R2 check prints its precondition (the field focused, `scrollTop > 0`,
      `Sortable.dragged` set) before its verdict.
- [ ] Human checklist (no gate sees it): at desktop and phone width in a real browser, tick,
      rename, add, trash and restore from rows and the pane; the open row doesn't flicker, the
      tick blooms, a new row flashes, a multi select's picker stays open; a 300-row list ticks
      without a visible stall; once in Safari.
- **Amended in build (2026-12-02):**
  - The watcher run alone over the 18 steps found only deliberate refusals, now named where they are
    caused: step 1's wrong door walks (400) and spent link (404), step 5's private project (404),
    step 8's old password (400), step 11's refused loop (403), step 12's trash (403), and the
    palette's offline (`sendError`), signed-out (401), server-error (500), bad-cursor (400) and
    lost-page (`net::ERR_FAILED`) cases. `#main > #view` is checked by an init script after every
    settle, which logs an error the watcher hears.
  - Step 19 found two faults, fixed in `cairn.js`. An unsent notes draft was lost: the page
    draws notes as a `div`, the open editor is a `form` of the same id, and idiomorph replaces
    a node whose tag differs; a form holding unsent text is now neither removed nor drawn
    twice. A tick's answer arriving after a sidebar move threw "Invalid re-target #main" (htmx
    resolves `HX-Retarget` from the control, gone from the document); an answer whose control
    left the page is now dropped (`htmx:beforeOnLoad`, on the control itself, since an event on
    a detached node reaches nothing above it).
  - At 375 px a row's title isn't an input (a tap opens the sheet), so the phone's focus,
    sort and race checks use the sheet: its title, a subtask line in its pane, and its Done
    pressed in the page (a pointer click scrolls the pane first). Drags are the desk's check:
    rows drag by their grip with a mouse. The race matches the pane's GET by path (it carries
    `?p=`).
  - Reloads load the URL the step navigated to. A page URL `/t/<id>` of a completed task
    forces "Show completed" on (the open task's row is drawn), so after completing the open
    task a reload of the page URL differs from the redraw, which draws the list from
    `Cairn-List` (PLAN § 6 compares the list URL and the pane URL; GOAL R1 reads "a reload").
  - The checkboxes of P3 and P4 ticked by mistake in the P2 commit are unticked here; P3's
    are ticked by this phase.
- **Review cycle 1 remediation (2026-12-02).** The findings are in `REVIEW.md` and the ruling
  is the foreman's. This phase was reopened for the remediation, and its `verify:` became P3's
  gate plus P4's (compression test, gone, lines, bench and MEASURED.md present); one run covers
  both.
  - [x] One rule for both regions (F1). The page says what each region shows, as the request
    goes out (`Cairn-List`, and `Cairn-Pane`, the pane's task, read from the pane itself
    rather than the address bar). `redraw` draws the pane from `Cairn-Pane` and names both
    back. htmx stamps headers at send time already (a queued request is issued afresh). The
    staleness came from the page changing between the send and the answer: the swaps run in a
    view transition, after the next request has gone. So every redraw now lands through
    `land()` in `cairn.js`, at once and without a transition. It morphs only the regions that
    still show what they showed when the change was sent, and drops the rest. A redraw for a
    control that has left the page lands the same way. Before, that answer was dropped whole,
    which would now lose a list the page still shows.
  - [x] Changes take turns; reads never wait (F2). `<main>` loses `hx-sync`. Instead, one
    `htmx:confirm` handler queues every change and sends it when the one before has its
    answer (the xhr's `loadend`). The soft confirm is asked first, through the same handler.
    Reads go straight out. An upload is a change.
  - [x] The morph never undoes what the person holds (F3). This rule replaces the special
    case for text and textarea fields and for the focused value. What survives:
    - a field, box or choice that differs from its default, until a redraw draws its value;
    - a `<details>`'s `open`;
    - an open popover's `style` (its place);
    - a form holding one of these is never removed or drawn twice.
  - [x] Step 19 checks each class on the desk:
    - a tick while a pane opens, and while it closes (the reviewer's queue probe, read held);
    - a tick answered after another pane opened;
    - a pane opened while an upload is held, with a tick waiting its turn;
    - a typed link URL and its open form, History closed, and the column menu's place,
      watched through the morph.
  - [x] At 375 px, the drag check asserts that the grip is shown, the drag starts, the redraw
    is held mid-drag, and the row lands at the drop (F4).
  - [x] New tests: a pane the viewer can't see is not drawn; the API's attachment bytes are not
    gzipped; the new row alone is marked fresh (F5). The reviewer's other two HTTP probes are
    adopted too: a non-editor's redraw is her load, and completing the open task keeps its
    pane.
  - [x] `tests/bench/redraw.py` is named in `AGENTS.md`'s commands and in
    `docs/architecture.md` (F6).
  - [x] idiomorph 0.8.0 is 0BSD: the registry's metadata and the LICENSE at the v0.8.0 tag
    agree. The README says so, and adds that 0BSD asks for no notice, so the vendored file is
    unchanged (F7). GOAL's "BSD licence" is the spec's record and is left as written.
  - Eight full-page goldens change: six by the dropped `hx-sync`, and four by the Add link
    form's handler (below).
  - Step 19's merge time is now timed from the answer arriving (`htmx:beforeOnLoad`), since
    the redraw's swap now settles inside cairn.js's `htmx:beforeSwap` listener.
  - The no-move-before check keeps STALLS[18] and [19]. The desk's held-state check ticks
    STALLS[37], which no other check uses; the scroll checks tick the last rows.
  - A redraw that lands through `land()` fires no `htmx:afterSwap`, so the field dialog's
    close moved into `land()`: a redraw answer means the change landed. The whole smoke's
    step 4 (fields added one after another) caught it.
  - A `<details>`'s `open` is held now, so the redraw no longer closes Add link after a
    link is sent. The form closes its own `<details>` where it already resets itself
    (its own `after-request`), so it behaves as before. The whole smoke's step 12 caught
    it.
- **Review cycle 1, the foreman's addition (R1b, 2026-12-02).** R1 left reads unordered:
  pane A's late answer could overwrite B's. The ruling: changes take turns, a read never
  waits, and a newer read of a region supersedes an earlier one still on its way.
  - [x] Reads: the latest wins. Every read into `#main`, `#view` or `#pane` draws the pane and
    the address (a view's answer carries the pane out of band). So one slot in `cairn.js`
    holds the latest such read, and an earlier one's answer is dropped at
    `htmx:beforeOnLoad`. Pickers, the palette and other lazy loads target their own elements
    and are untouched.
  - [x] Step 19 holds pane A's answer, opens B, and releases A: B shows and the URL names it.
    It does the same again with a tick held across both opens: the list is redrawn, and the
    tick's answer leaves B's pane alone. On R1's `cairn.js` the first case is red
    ("asked for 58 last, shows 23").
  - [x] MEASURED.md has the browser tick after review 1 beside P4's.
  - The ruling said to abort the earlier read. An aborted xhr goes through htmx's error path,
    which logs `htmx:sendAbort` and `htmx:afterRequest` as console errors on every superseded
    read, and the smoke's watcher fails on them. Dropping the answer gives the same page with
    no errors; the earlier read still costs the server one answer.
- **Verify:** the frontmatter's `verify:` (step 19 alone, the suite, the whole smoke with the
  watcher).
- **Touches:** `tests/browser/{step10,smoke,redraw,sorting,grouping,subtasks,palette,columns}.py`,
  `AGENTS.md` (Commands: the new step and port).

## Phase P4 — Compressed answers, the redraw measured, and the ledger
**Satisfies:** R6, R7 · **Depends on:** P3
**Goal:** the app gzips its answers (GOAL Q5); R7's size and server time stated for base and
head, raw and compressed; the cycle's deferrals recorded.

- [x] `src/cairn/web/__init__.py` (high-blast-radius; this change alone signed off by the
      maintainer, GOAL Q5): `compression_config=CompressionConfig(backend="gzip",
      gzip_compress_level=6, exclude=[r"^/a/\d+/file$", r"^/api/v1/attachments/\d+/file$",
      "^/mcp"])` on `Litestar(…)`, and the module docstring says so. Nothing else in the file
      changes. `docs/deploy.md` says the app compresses its pages itself (behind a proxy that
      compresses too, nothing changes). Research: `research/05-compression.md`.
- [x] `tests/test_compression.py` (~30 lines): an htmx GET of a project's list with
      `Accept-Encoding: gzip` answers `Content-Encoding: gzip` and `Vary: Accept-Encoding`, and
      its decoded body equals the answer without `Accept-Encoding`; `GET /a/<id>/file` of an
      uploaded attachment and a keyed request to `/mcp` carry no `Content-Encoding`.

- [x] `tests/bench/redraw.py` (on `tests/bench/search.py`'s model): a project of 300 rows in 3
      sections, two field columns, 2 parents' subtask rows open, a pane open; tick one task from
      its row, alternating done and undone; print p50, p95 and bytes of the answer with and
      without `Accept-Encoding: gzip` (on the head the server compresses; on the base, the bench
      gzips the raw body at level 6 for comparison), and the list and pane loads beside it. It sends both the base's form values and the head's
      `Cairn-List`, so one file runs on either tree.
- [x] Run it on the head and on the base (a `git worktree` of `$(git merge-base HEAD
      origin/main)` under `$TMPDIR`, `PYTHONPATH` at it), and write both tables (raw and
      compressed size per tick at 300 rows, server time with and without compression), the host
      class, and step 19's merge time to `spec/list-region-refresh/MEASURED.md` for the PR to
      quote. It
      is an artifact R7 is graded on, so the orchestrator grades it, not the blind reviewer.
- [x] Deferral ledger: walk every earlier phase's body and commit bodies since the plan's last
      commit for "do not fix here", "known limitation", "follow-up", "deferred"; each has an
      `issues/{slug}.md` (from the ISSUE template, `status: unshaped`, `lane: public`) and a
      `ROADMAP.md` entry. Headings and the factory's own amendment lines are not entries.
- **Amended in build (2026-12-02):**
  - The MCP's exclusion is `mcp.EXCLUDE` (`^/mcp/?$`), the pattern CSRF already leaves it out
    by, not a second spelling of it.
  - The bench also takes `--browser PORT` (the foreman's ask at the build): it serves the same
    list and times, in headless Chromium, a tick's answer from arriving to settled, on both
    trees. `MEASURED.md` carries it beside the server's numbers.
  - The deferral ledger is empty: no phase body or commit body since the plan names a
    deferral, so no issue is seeded.
- **Verify:** the frontmatter's `verify:` (the bench file and `MEASURED.md` exist; the
  compression test; the R6 gates; the full profile verify).
- **Touches:** `src/cairn/web/__init__.py`, `docs/deploy.md`, `tests/test_compression.py`,
  `tests/bench/redraw.py`, `spec/list-region-refresh/MEASURED.md`, `issues/`, `ROADMAP.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[refactor]` commit; stop and
   report.
