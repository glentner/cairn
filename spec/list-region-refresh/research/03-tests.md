# Research 03: building the gates for R1, R2, R5 and R7

Read-only probes ran on the base tree (`$WT` at 9ad684e) with the Litestar test client. The scripts stayed in a temporary directory and are not in the repo.

## 1. R1's equivalence test

**Findings.**
- **An htmx GET is byte-stable.** Two htmx GETs in a row gave identical bytes for every URL tried: `/p/<id>`, `/p/<id>?completed=1`, `/`, `/teams/<id>`, `/people/<id>`, `/t/<id>?p=…` and `/t/<id>?mine=1`. Fragments carry no CSRF token: the token only appears in the full layout and in forms, and `normalise` already handles both.
- **The fresh load must be put together from two GETs. A direct load of `/t/<id>` is the wrong oracle**, for three reasons:
  - `task_view` forces `completed=bool(task.completed_at)` and passes `open_id`, which adds ` is-open` to the row.
  - On the team and person pages, `/t/<id>` draws the *project* list, and `teams/team.html` and `people/person.html` have empty `{% block pane %}`. The plan has to add `{% if detail %}{% include "components/task_detail.html" %}{% endif %}` to both.
  - The pane URL a row pushes is `/t/<id>`, with no `p`. `p` arrives only through the list's inherited `hx-vals`, so `HX-Current-URL` does not carry it.

  The oracle is therefore `L = GET(list_url, HTMX)`. If a pane is open, take `P = GET(pane_url, HTMX)` and replace the one `<div id="pane" hx-swap-oob="innerHTML"></div>` in `L` with `…>{P}</div>`. Here `pane_url` is `/t/<id>?p=<pid>` on a project page, `?mine=1` on My Tasks, and bare on team and person pages. `projects/list.html` and `mine/list.html` include the pane with no surrounding whitespace, so a byte-equal answer is reachable.
- **Normalisation needed:**
  - Reuse `tests.test_row_html.normalise`. It covers CSRF, `?v=`, "just now"/"N min ago" (which can flip at a minute boundary) and history instants.
  - Strip three answer-only marks: ` is-fresh` (`task_branch` with `fresh=True`, My Tasks' `added`), ` autofocus` (`focus_section`, `focus_quick_add`) and ` is-open` (`open_id`). Better still, the plan drops these marks from the answer and leaves focus to the client (R4).
  - `<title>` and ids need nothing.
- **A real bug byte-equality will catch:** `project_page` and `mine_page` render `{**context, **extra}`, so pane keys (`mine`, `homes`, `parent`, `people`, `teams`, …) override the list's own keys.
- **Headers are outside the byte compare:** assert them separately (no `HX-Push-Url`, plus the plan's swap headers).
- **On base, R1 fails for every change, not just the five holes:** each base answer is a piece, never the page. The discriminating base predicate is §4's orphan-OOB check.
- **Cost:** `tests/test_row_html.py` runs 53 tests in 8.7 s (about 0.12 s each, mostly the world); a list GET in `tree` is 9 ms, so a change plus two GETs is about 30–40 ms.

**Implications for PLAN.**
- **New file `tests/test_redraw.py`, about 250–300 lines.**
  - Build on `tests.test_subtask_rows.tree` (the matrix plus subtasks) and on `test_row_html`'s `normalise`, `answers_used`, `assert_the_rules` and `CASES`-style helpers.
  - The viewer must be able to make every change on every page. Add an editor, for example make the Stewards (who edit the Conference) hold some tasks and assign a few to one of them.
- **Parametrize by page configuration (8), and walk the changes inside each test:**
  - Project lists (4):
    - plain, with the pane open on a top-level task;
    - "Show completed" on, 2 parents open, pane open on a subtask;
    - sorted by due date, parents open, no pane;
    - grouped by a field, manual order, pane open.
  - My Tasks with completed off and pane open, and with completed on.
  - The team page with its pane open.
  - The person page.
- **The walk, about 11 steps in order:** rename, set a field value, complete, reopen, add a task, add a subtask, move (manual-order project pages only), add a home, remove a home, attach a file (`samples.png()` multipart), trash, restore.
  - Pages without a control skip it. Vary `from`: equality with an origin-blind load also checks R6.
  - After each step:
    - assert `normalise(answer) == normalise(fresh)`;
    - assert every `hx-swap-oob` target in the answer exists in the page it answered;
    - assert `assert_the_rules`, and that `unsettled_asks` is empty.
  - Collect failures per step, then fail once with a unified diff of the one-tag-per-line forms (first 40 lines).
- **Roughly 85 comparisons in 8 tests, about 4–5 s.** One test per change × configuration would be about 13 s, roughly +40% on a 30 s suite.
- **What byte-equality can't catch:**
  - the answer and the load being wrong in the same way (a list-page bug). That is acceptable for R1, which is relative to a load;
  - whether cairn.js really sends the headers the test hand-writes;
  - the morph, focus and scroll;
  - cost.

  The browser step (§3) covers the first two of these; R7's tests cover cost.
- **Existing tests that go:**
  - `test_subtask_rows.py`: about 12 OOB-routing tests (lines ~753–1030, built on `oob_row`).
  - `oob` mentions in `test_projects` and `test_teams` (6 each) and in `test_fields` (4).
  - 39 of the 50 goldens contain `hx-swap-oob`. The roughly 25 fragment `CASES` become whole lists of about 40 KB each.

  Consider cutting the fragment goldens to a few, in the goldens' own commit (§ Invariants 9).

## 2. R7's statement budget

**Finding.** The pattern already exists:
- `tests/test_row_rights.py` → `statements(db, monkeypatch)` puts a trace on every connection and patches `cairn.db.connect` for readers opened later. Its `counted` fixture and `more_rows(db, w, page, start, stop)` feed `test_a_list_spends_the_same_statements_for_2_rows_and_40[project|team|mine|person]`.
- `test_subtask_rows.py` adds the open-rows and expansion versions.

Each of these runs in under 0.15 s.

**Implications.** Add `test_a_redraw_spends_the_same_statements_for_20_rows_and_200[page]` to `test_redraw.py`, with the four `PAGES` and the viewers from `test_row_rights`:
1. Warm up once.
2. Tick one task with the pane open and measure.
3. Grow the list to 200 rows with `more_rows(…, 20, 200)`.
4. Untick and measure again.

Assert that the total statements and the rights statements are equal at 20 and 200. The write's own statements (UPDATE, activity, FTS triggers) are constant.

Optionally bound double reads: statements(answer) ≤ list GET + pane GET + write, each measured alone; and run a second change (add subtask). About 60 lines, under 1 s.

## 3. R5's console check and step 19

**Findings.**
- **Today, no step listens to the console.**
  - `page.on("pageerror")` is attached page by page, and only on some pages: in `step10`, `sorting`, `grouping`, `subtasks` and `palette`.
  - Steps 1–13 in `smoke.py` listen to nothing.
- **How pages are made.** Every page comes from `browser.new_context(...).new_page()`, using the single `Browser` that `smoke.main()` launches and passes to every module.
- **How htmx reports errors.** The vendored htmx 2.0.11 logs every error event as `console.error("<name>, <target>")`, for example `htmx:oobErrorNoTarget, #task-12`. The names in the build:
  - targeting and swapping: `oobErrorNoTarget`, `partialErrorNoTarget`, `targetError`, `swapError`;
  - others: `onLoadError`, `evalDisallowedError`, `historyCacheError`, `historyCacheMissLoadError`, `responseError`, `sendError`.
- **Which names must not fail the smoke.** `responseError` fires on the deliberate 403/422 refusals (cairn.js already handles it), and `sendError` fires on step 10's offline check. Both must not fail.

**Implications.**
- **One watcher, about 25 lines,** in `tests/browser/step10.py` (already the shared module) or a new `tests/browser/console.py`.
  - `watch(browser) -> list[str]` replaces `browser.new_context` on that instance with a wrapper.
  - The wrapper attaches `context.on("console", …)` and `context.on("weberror", …)` to every context.
  - It records messages matching `^htmx:(oobErrorNoTarget|partialErrorNoTarget|targetError|swapError|onLoadError)\b` and every uncaught error.
- **Wiring in `smoke.main()`, about 8 lines.** Call `errors = watch(browser)`. After each step, a non-empty list turns PASS into FAIL with the messages, then is cleared. Each module's own `main()` gets the same one call (6 modules), so standalone runs agree.
- **Run the smoke on base once with only the watcher:** old steps may already log these errors.
- **Step 19 in a new `tests/browser/redraw.py`, about 350–400 lines** (`subtasks.py` is 449), on port 8799. Its scaffolding is `seed(data)` on top of `step10.seed`, then `step10.serve`, `step10.sign_in` and `sorting.settle`. In `smoke.py`, it adds `REDRAW_PORT`, a `step19` wrapper (about 20 lines, as in `step16`) and a docstring line.
- **After every action, check against a reload.** Use a helper, `same_as_reload(page)`: compare row ids, their order, `is-done`, count text and chevron state in `#view` against a second page in the same context loading `data-list-url`. This is the browser half of R1, and it covers what cairn.js really sends.
- **Walk the five Problem cases through the UI:**
  1. On My Tasks, tick an open subtask of a hidden completed parent.
  2. Untick a hidden completed subtask's line in its parent's pane.
  3. Load `/t/<id>?mine=1` for a task that isn't yours and edit the title.
  4. Trash a parent after one of its subtasks was trashed alone, then restore that subtask from its pane and edit it.
  5. Set a field value in a subtask's pane while its parent is closed.

  After each one, run `same_as_reload` and expect no console error.
- **R2 at 1440 and at 375 px:**
  - **Focus and caret.** Use `page.route` to hold a tick's answer, type into another text field, release the answer, then assert focus, the field's value and its `selectionStart`.
  - **Scroll.** Seed about 60 rows. Check `scrollY` and the list's `scrollLeft`, both ±1 px, across a tick near the bottom.
  - **Pane.** The pane stays open, and its `scrollTop` is kept across a list tick.
  - **Drag.** Start the drag with `mouse.down` and a move on a grip (as `grouping.drag` does) while a held answer lands. Then drop, and check the order after a reload.
  - **Uncertain:** releasing a held `route` later from sync Playwright; prove it first.

## 4. The five Problem cases on base: all five reproduced

Method: an htmx GET of the page, plus the open pane's GET, then the change with the headers and fields the page sends today. Then list every `hx-swap-oob` target in the answer that has no `id` in the page as drawn. The pane's own pieces are correctly found in the pane. World: `tree`.

| case | the change | orphan target(s) |
|---|---|---|
| 1 | tom, My Tasks, `owned` completed, tick `owned_sub` from its row | `task-<owned>` |
| 2 | asa, Conference, `parent` open, untick `done_sub` from `parent`'s pane | `task-<done_sub>` |
| 3 | uma, My Tasks, pane `/t/<stray>?mine=1`, rename | `task-<stray>`, the `restore-mine.uma` golden's piece |
| 4 | uma, `parent` trashed after `binned_sub`, restore `binned_sub`, then complete it (list and My Tasks) | `branch-<parent>` (list restore), `task-<parent>` (list edit, My Tasks), `task-<binned_sub>` (My Tasks edit) |
| 5 | asa, Conference, `parent` closed, set Venue in `child`'s pane | `fv-row-<child>-<venue>` |

Control: a top-level row's tick with the pane open on that same row gave no orphans.

**Implications.** Add `test_no_answer_sends_a_piece_the_page_doesnt_draw`, parametrized over these 5 cases (6 with case 4's two pages), about 70 lines. It fails on base for exactly these cases. On the head it is vacuous: the answer's only OOB is `#pane`. Keep the same predicate inside R1's walk as the lasting guard.

## 5. R7's measurement

**Finding.** `tests/bench/search.py` is the model: it builds through the real migrations, runs `TestClient` in process, has a `timed()` helper returning p50 and max, and pytest doesn't collect it. The sketch below ran on base with 300 rows in 3 sections, 2 columns, 2 parents open (6 subtasks each) and a pane open on another task, ticking one task from its row, 30 runs:

| request | p50 ms | p95 ms | bytes | gzip |
|---|---|---|---|---|
| base answer (tick) | 1.4 | 1.7 | 2,236 | 851 |
| htmx GET list (311 rows) | 31.8 | 40.5 | 726,828 | 26,560 |
| htmx GET pane | 1.1 | 1.2 | 9,454 | 2,637 |

The head's answer is about list + pane: roughly 736 KB, about 33 ms plus the write on this host. That is about 330 times the bytes and about 25 times the time of base, at roughly 2.3 KB per row. The app has no compression middleware.

**Implications.**
- **`tests/bench/redraw.py`, about 120 lines.**
  - Build as above with a cheap argon2 hash, sign in through `/login`, and alternate `done=1` and `done=0`.
  - Send both base's fields (`p`, `from`, `HX-Current-URL`) and the head's list-URL header, so one file runs on either tree. On base, run it from a `git worktree` of the cycle's base after the rebase, with `PYTHONPATH` set to that worktree.
  - Print p50, p95, bytes and gzip bytes for the answer, and the list and pane loads beside it.
- **Re-measure after the rebase** onto `list-wide-columns`, which changes row HTML.
