---
slug: search-palette
title: A search palette, and a page for each person
kind: feature
appetite: big
status: in_review
branch: feature/search-palette
base: main
current_phase: P6
last_updated: '2026-12-02'
phases:
- id: P1
  name: The person page, and a person's url
  status: done
  satisfies:
  - R11
  - R12
  - R15
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && ! git grep -nF 'no page yet' -- src docs && git grep -qF '/people/' -- docs/api.md && git grep -qF 'people.py' -- docs/architecture.md && uv run pytest && uv run pytest -p no:cacheprovider tests/test_people.py::test_a_person_page_shows_who_they_are_and_their_teams tests/test_people.py::test_it_lists_their_open_visible_tasks_soonest_first tests/test_people.py::test_rows_offer_only_the_viewers_edits tests/test_people.py::test_the_email_shows_to_an_admin_only tests/test_people.py::test_a_missing_or_disabled_person_is_404_to_anyone tests/test_people.py::test_it_loads_by_itself_and_as_a_swap tests/test_people.py::test_the_read_uses_the_open_assignee_index tests/test_search.py::test_a_person_links_to_their_page tests/test_row_rights.py tests/test_row_html.py && uv run python -m tests.browser.smoke
- id: P2
  name: The palette's answer, from the search's own function
  status: done
  satisfies:
  - R3
  - R4
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && git grep -qF '/palette' -- AGENTS.md && git grep -qF 'routes/palette.py' -- docs/architecture.md && uv run pytest && uv run pytest -p no:cacheprovider tests/test_palette.py::test_the_palette_shows_what_the_search_answers tests/test_palette.py::test_details_per_kind tests/test_palette.py::test_the_excerpt_shows_only_when_it_differs tests/test_palette.py::test_nothing_found_has_no_groups tests/test_palette.py::test_marks_follow_the_index_reading tests/test_palette.py::test_marks_stop_where_the_search_stops tests/test_palette.py::test_only_titles_and_excerpts_are_marked tests/test_palette.py::test_text_is_never_markup tests/test_palette.py::test_marks_are_elements_not_text tests/test_palette.py::test_more_ends_a_group_with_more tests/test_palette.py::test_one_kind_pages_with_its_cursor tests/test_palette.py::test_nothing_found_in_one_kind_has_no_group tests/test_palette.py::test_a_stale_page_token_is_a_bare_400 tests/test_palette.py::test_signed_out_is_401_not_a_redirect tests/test_palette.py::test_the_answer_is_never_cached tests/test_palette.py::test_the_api_still_refuses_a_session tests/test_search.py && uv run python -m tests.browser.smoke
- id: P3
  name: Opening and closing the palette, everywhere
  status: done
  satisfies:
  - R1
  - R2
  - R13
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && git grep -qF 'palette.js' -- docs/architecture.md && git grep -qF 'tests.browser.palette' -- AGENTS.md && git grep -qF '8797' -- AGENTS.md && git grep -qF '8797' -- tests/browser/palette.py && uv run pytest && uv run pytest -p no:cacheprovider tests/test_pwa.py tests/test_row_html.py tests/test_row_rights.py && uv run python -I spec/search-palette/verify/palette_checks.py P3 && uv run python -m tests.browser.smoke
- id: P4
  name: Results as you type, and going to one
  status: done
  satisfies:
  - R2
  - R3
  - R4
  - R5
  - R7
  - R8
  - R9
  - R14
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && uv run pytest && uv run pytest -p no:cacheprovider tests/test_palette.py tests/test_people.py tests/test_pwa.py && uv run python -I spec/search-palette/verify/palette_checks.py P4 && uv run python -m tests.browser.smoke
- id: P5
  name: A comment result lands on its comment
  status: done
  satisfies:
  - R10
  depends_on:
  - P4
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && uv run pytest && uv run python -I spec/search-palette/verify/palette_checks.py P5 && uv run python -m tests.browser.smoke
- id: P6
  name: The rest of a kind, and the cycle's close
  status: done
  satisfies:
  - R6
  depends_on:
  - P5
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && git grep -qiF 'palette' -- README.md && git grep -qF 'tests.browser.palette' -- README.md && uv run pytest && uv run pytest -p no:cacheprovider tests/test_palette.py && uv run python -I spec/search-palette/verify/palette_checks.py P6 && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: a7ba17d6b0019310cf3091f49423694b156fee33
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — A search palette, and a page for each person

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/search-palette/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch and the profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`). R2, R3 and
  R4 appear twice: P2 delivers R3's and R4's answer and P4 shows it; P3 delivers R2's control and
  layout and P4 its results.
- `depends_on`: phase ids that must be `done` first.
- `parallel`: every phase touches the coupled core (`src/cairn/web/api/`, `src/cairn/web/static/`
  with `assets.py`, or both), so none is parallel.
- `hammerable`: `false` everywhere: each phase is a GOAL criterion.
- `hill`: `uphill` → `crest` → `downhill`.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the calling
  shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code
  and the `TECH.md` state change. The branch commit subject is code-build's
  (`$KB/skill/code-build.md` → Step 6), not restated here; branch commits are squashed away at
  `code-publish` per the profile's `landing`. Trailers follow the profile's `branch commits`.
  Staging follows code-build Step 6 (by path).
- **Goldens (P1, P3):** a phase that adds or changes `tests/golden/rows/` lands them in a second
  commit of their own, right after the phase's commit, written with
  `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py` (§ Invariants § 9; PLAN deviation 1).
  The phase's `verify:` runs on the tree holding both. No other phase changes a golden: a golden
  diff outside P1 and P3 is a bug.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and the suite-time report the previous cycle's last phase carried.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  docs it names change **in the same commit**.
- **Cycle rules.**
  - **Every `git grep` gate reads the index:** it searches tracked files only, so a new file is
    invisible to it (and to the spec-id check) until it is staged. Stage the phase's files by path
    before running `verify:` (code-build Step 4, "Gates that read committed state").
  - Every gate runs `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests`: no spec ids in source or
    tests; tests and check labels are named by behaviour.
  - **The smoke is each `verify:`'s last command,** alone, so the foreman's shared smoke lock can
    hold just it. The palette module also runs once before it, inside the frozen gate, on its own
    port 8797, which no other cycle binds.
  - The palette's smoke step is named by its module, `tests.browser.palette`, never by its step
    number: `main` already has grouping as step 15, and subtask-rows adds 16, so the number
    changes at rebase.
  - **The frozen gate** `spec/search-palette/verify/palette_checks.py <phase>` runs
    `python -m tests.browser.palette` from the root, keeps its log at
    `.local/search-palette/palette-<phase>.log`, and requires: exit 0; `tests/browser/smoke.py`
    importing `palette` in its `from tests.browser import …` line; and every label the phase owes
    (its own and every earlier phase's, listed below) printed as `  ok  <label>: <what>`, exactly,
    with no colon in the label. It is frozen: a label is changed only by the foreman superseding
    the gate.
  - The fragment's markup, the status texts, and the controls' `aria-label="Search"` are PLAN § 2's
    contract; the smoke finds things by role, label, id and `data-` attribute from it, never by
    styling classes.
  - No migration. No change to `src/cairn/db/search.py`, which search's remediation owns, beyond
    what a rebase brings.

---

## Phase P1 — The person page, and a person's url
**Satisfies:** R11, R12, R15 · **Depends on:** —
**Goal:** `/people/<id>` shows a person, their teams and their open tasks the viewer can see; the
search and the MCP answer it as a person's `url`.

- [x] `src/cairn/db/tasks.py`: `for_assignee(conn, me, person_id)`, `TEAM_TASKS` with
  `t.assignee_id = :person` in place of `t.team_id = :team` (PLAN § 2, "The person page").
- [x] `src/cairn/web/routes/people.py`: `GET /people/{person_id:int}`; 404 for a missing or
  disabled person, to anyone; `teams.of_user`, `for_assignee`, `settle(…)`, `visible_homes_of`;
  `email` only for an admin viewer; `page(…, mine=True, here=f"/people/{id}")`. Register it in
  `routes/__init__.py`.
- [x] `templates/people/person.html`, modelled on `teams/team.html` (heading, username, email when
  given, team chips linking `/teams/<id>`, rows, empty state, `data-list-url`).
- [x] `src/cairn/web/api/search.py` `_person`: `url=f"/people/{row['id']}"`.
  `src/cairn/web/api/schemas.py`: the `url` comment (no "no page yet"). `src/cairn/web/mcp.py`:
  the `search` docstring's "null for a person, who has no page yet" becomes the page's path —
  **docstring only; this is a high-blast-radius path** (§ Invariants), so the commit body says so.
- [x] `docs/api.md` § Search: a person's url is `/people/<id>` (an example among the others);
  drop the "no page yet" sentence. `docs/architecture.md`: name `routes/people.py` and
  `templates/people/` in the map.
- [x] `tests/test_people.py` (modelled on `tests/test_polish.py`'s team-page tests, with its
  `people` fixture), each test named in `verify:`:
  - `test_a_person_page_shows_who_they_are_and_their_teams`: name, username, each team as a link
    to `/teams/<id>`.
  - `test_it_lists_their_open_visible_tasks_soonest_first`: their open tasks only, soonest due
    first (undated last); not completed, trashed, assigned to someone else, owned only by their
    team, or in a private project the viewer can't see; subtasks included.
  - `test_rows_offer_only_the_viewers_edits`: an admin, a member and a view-only viewer each see
    the controls the rule gives them, no more (as the team page's test).
  - `test_the_email_shows_to_an_admin_only`.
  - `test_a_missing_or_disabled_person_is_404_to_anyone`: an unknown id and a disabled person,
    asked by an admin and by a member.
  - `test_it_loads_by_itself_and_as_a_swap`: the full shell on a direct load, the view alone with
    `HX-Request`; signed out, a redirect to sign in.
  - `test_the_read_uses_the_open_assignee_index`: `EXPLAIN QUERY PLAN` of `for_assignee` searches
    `task` by `task_assignee_open`, no `SCAN t` (as `tests/test_polish.py`'s team read).
- [x] `tests/test_search.py::test_a_person_links_to_their_page`: grouped and one-kind answers,
  through `/api/v1` and the MCP tool, give `/people/<id>`; update the existing person-hit
  assertion (`"url": None`).
- [x] `tests/test_row_rights.py`: a `"person"` entry in `PAGES` (and a branch in `more_rows` that
  assigns rows to one person), so the statement-count test covers the page.
  `tests/test_row_html.py`: cases `person.ada`, `person.tom`, `person.oz`, `person-full.tom`, and
  `/people/<id>` in `test_every_answer_a_list_page_uses_is_the_rules` (its count follows).
- [x] Then the goldens commit: the four new `person*` goldens, alone.
- **Build note (amendment):** `for_assignee`'s statement and `TEAM_TASKS` come from one
  builder, `_open_tasks(where)` in `src/cairn/db/tasks.py`, so the two pages' reads differ only
  in their predicate by construction rather than by a copied statement. `schemas.Hit.url`
  narrowed to `str`. The statement-count test's person page is Oz's, viewed by Asa (Oz holds no
  matrix rows, so the drawn count is exactly the added rows); the goldens' person is Asa.
- **Verify:** the frontmatter's `verify:` (lint, format, spec ids, no "no page yet" in `src/` or
  `docs/`, the docs greps, the suite, the named tests and both rights files, the smoke last).
- **Touches:** `src/cairn/db/tasks.py`, `src/cairn/web/routes/people.py`,
  `src/cairn/web/routes/__init__.py`, `src/cairn/web/templates/people/person.html`,
  `src/cairn/web/api/search.py`, `src/cairn/web/api/schemas.py`, `src/cairn/web/mcp.py`
  (docstring), `docs/api.md`, `docs/architecture.md`, `tests/test_people.py`,
  `tests/test_search.py`, `tests/test_row_rights.py`, `tests/test_row_html.py`,
  `tests/golden/rows/person*`.

## Phase P2 — The palette's answer, from the search's own function
**Satisfies:** R3, R4 · **Depends on:** P1
**Goal:** `GET /palette` answers the search's results for the signed-in person as the fragment PLAN
§ 2 defines, every title and excerpt marked by the index's own reading of the query.

- [x] `src/cairn/web/api/search.py`: `searched(q)`, and `search_for` takes its words from it
  (PLAN § 2, deviation 3). No other change to the search.
- [x] `src/cairn/web/routes/palette.py`: `GET /palette` (`q`, `kind`, `cursor`); `search_for` with
  the default limit, or `PAGE = 20` with a kind; `Invalid` → a bare 400; `Cache-Control:
  no-store`; `fragment(…, "palette/results.html", …)`. `mark(texts, found)` with FTS5
  `highlight()` on a private in-memory table (`cairn.db.search.TOKENIZER`, MATCH
  `cairn.db.search.some(found)`), sentinels `\x01`/`\x02`, NUL scrubbed, escaped before marking.
- [x] `templates/palette/results.html`: exactly PLAN § 2's markup (root `data-palette`, `data-q`,
  `data-kind`, `data-next`, `data-none`; groups `role=group` labelled by their heading; options
  `<a role=option id=palette-<kind>-<id> href=url data-kind>`; the "more" option
  `id=palette-more-<kind> data-more=<kind>`; per-kind details).
- [x] `AGENTS.md` § Invariants § 8: one line, the palette reads the search only through `/palette`,
  which calls `search_for` and adds nothing of its own. `docs/architecture.md`: `routes/palette.py`
  and `templates/palette/`.
- [x] `tests/test_palette.py`, each test named in `verify:`:
  - `test_the_palette_shows_what_the_search_answers`: for several texts and for an admin and a
    member, the fragment's groups (in order, empty ones absent) and each group's option ids and
    hrefs, in order, equal `search_for`'s answer for the same person and text; a private
    project's task is absent for the member, as in the search.
  - `test_details_per_kind`: a task's home project names and "Done"; a comment's task title and
    author; a person's username, and email for an admin only; a project's "Archived" and
    "Private".
  - `test_the_excerpt_shows_only_when_it_differs`.
  - `test_nothing_found_has_no_groups`: `data-none`, no `role=group`.
  - `test_marks_follow_the_index_reading`: `bud rev` marks "Budget" and "review"; `resume` marks
    "Résumé"; `σισ` marks nothing in "Σίσυφος"; `a.b` marks "a.b" and not "ab"; `strasse` marks
    nothing in "Straße".
  - `test_marks_stop_where_the_search_stops`: the marked words are exactly the matches of
    `searched(q)`'s words, whatever that list is (it holds whichever function holds search's cut);
    with single-word tokens, a ninth distinct word is never marked. Don't pin `searched`'s own
    list (`b bud` changes with search's remediation, PLAN § 2).
  - `test_only_titles_and_excerpts_are_marked`: no `<mark>` in meta (project names, usernames,
    authors).
  - `test_text_is_never_markup`: a title `<b>bold</b> **strong** &amp;` shows as those characters
    (escaped), with marks only where a word matches.
  - `test_marks_are_elements_not_text`: parsed, the fragment holds `mark` elements around the
    matched words, and its source never holds `&lt;mark` (PLAN § 2: escape, then mark, on a plain
    string).
  - `test_more_ends_a_group_with_more`: a "more" option ends a group exactly when the search says
    more exist.
  - `test_one_kind_pages_with_its_cursor`: `kind=task` gives 20, then the cursor's page, until no
    `data-next`; the concatenation equals `search_for`'s one-kind pages.
  - `test_nothing_found_in_one_kind_has_no_group`: a kind's first page with nothing is
    `data-none` with no `role=group` (no heading).
  - `test_a_stale_page_token_is_a_bare_400`: a cursor for another `q` or `kind`, or garbage: 400,
    empty body; a bad `kind`: 400.
  - `test_signed_out_is_401_not_a_redirect`: with `HX-Request`, 401; never a 200 login page.
  - `test_the_answer_is_never_cached`: `Cache-Control: no-store`.
  - `test_the_api_still_refuses_a_session`: `/api/v1/search` with a session cookie and no key is
    still 401 (Q19).
- **Build note (amendment):** no `searched(q)`. Search's remediation put the 1,024-character
  read and the eight-token cap in `cairn.db.search.words()` (PLAN § 5, first question), so
  `searched` would only have returned `index.words(q)`: one more name for a reader to follow
  and nothing it decides. The palette marks with `index.words(q)`, the call `search_for`
  makes, and `api/search.py` is unchanged; `test_marks_stop_where_the_search_stops` pins
  the marks to `index.words(q)`'s matches. The route's `mark()` returns a map from each text
  to its marked HTML, which the template reads by the hit's title and excerpt.
- **Verify:** the frontmatter's `verify:` (lint, format, spec ids, the docs greps, the suite, the
  named tests and `tests/test_search.py`, the smoke last). No browser check yet: nothing in the
  shell calls the route.
- **Touches:** `src/cairn/web/api/search.py`, `src/cairn/web/routes/palette.py`,
  `src/cairn/web/routes/__init__.py`, `src/cairn/web/templates/palette/results.html`, `AGENTS.md`,
  `docs/architecture.md`, `tests/test_palette.py`.

**Remediation, review cycle 1 (2026-12-02, R1): D1, ruled fix now** (`REVIEW.md` → D1). The
review approved; no phase is reopened, and the frontmatter keeps `in_review`.
- [x] The marks read the search's own tokenizer database: `db.search._tokenizer()` declares the
  `marked` table beside `probe`, and `db.search.highlight(texts, found)` beside `some()` runs the
  insert, `highlight(marked, 0, char(1), char(2))`, `MATCH some(found)` and delete under the same
  lock, returning each matched text's place and its highlight. The SQL and the MATCH string are
  unchanged. The route's `mark()` keeps only the sentinel scrub, the escape and the sentinels'
  replacement by `<mark>`; `_marker` and the route's `sqlite3`, `threading`, `cache` and
  `connect` imports are gone. `docs/architecture.md` names `cairn.db.search.highlight`.
- **Verify:** the R1 gate, on the final tree: lint, format, the full suite (the mark tests in
  `tests/test_palette.py` unchanged), and `python -m tests.browser.palette` on a free port (its
  `marks` and `literal text` checks). The smoke is left to CI.

## Phase P3 — Opening and closing the palette, everywhere
**Satisfies:** R1, R2, R13 · **Depends on:** P2
**Goal:** On every app page, at every width, Cmd/Ctrl+K and a visible control open an empty
palette with the hint; Esc, the chord or the close button close it, with focus back where it was.

- [x] `layouts/app.html`: the `#palette` dialog (PLAN § 2), and the top bar's control.
  `components/sidebar.html`: the sidebar's control. `components/task_detail.html`: the sheet
  bar's control, shown only where the pane is a full-screen sheet.
- [x] `static/js/palette.js`: the chord (capture phase, `navigator.platform`'s modifier,
  `preventDefault`, nothing more while another dialog is open), opening (the drawer closed first,
  focus remembered, empty, the hint, `showModal`, the box focused), closing (Esc, chord, button,
  backdrop; focus returned). `cairn.js`: expose the drawer's close if the palette needs it.
- [x] `assets.py`: `PALETTE`, in `SHELL`; `base.html`: its `<script defer>` after `cairn.js`.
- [x] `cairn.css`: a "Palette" section (wide card; full viewport below 720 px; safe areas; 16 px
  box; 44 px targets); the controls at each width.
- [x] `tests/browser/palette.py` (PLAN § 2, "The smoke's palette step"): `PORT = 8797`, `seed`,
  `palette(…)`, `main()`; `smoke.py`: import it, `PALETTE_PORT = 8797`, a `Smoke.step<N>` like
  `step14`, its line in the docstring's step and port lists. `AGENTS.md`: the
  `uv run python -m tests.browser.palette [--shots DIR]` command and 8797 in the smoke's ports;
  `README.md`'s smoke line and `docs/architecture.md`'s command block follow (`palette.js` in the
  map).
- [x] Labels this phase owes (each `  ok  <label>: <what>`; what each asserts):
  - `chord opens @wide`, `chord opens @phone`: `ControlOrMeta+k` from a list page opens
    `#palette`; the `role=combobox` box is focused and its value empty.
  - `chord in a field @wide`: with focus in a text field (quick add, or a comment box), the chord
    opens it the same way.
  - `chord prevents default @wide`: a bubbling `keydown` listener the test adds on `window`
    records `defaultPrevented` true for the chord.
  - `esc closes @wide`: Esc (from the focused box) closes it.
  - `chord closes @wide`: the chord with it open closes it.
  - `focus returns @wide`: after Esc and after the chord, `document.activeElement` is the element
    focused before opening (a text field once, a list row's control once).
  - `no data or url change @wide`: from a page with no unsaved edit, opening and closing (by Esc,
    by the chord, by the close button) leaves `location.href` and the history length unchanged
    (in a fresh tab), and the database's task, comment and activity counts unchanged.
  - `list keys stand down @wide`: with a row selected by `j`, open the palette, press `j`, `k`,
    `x`, `n`, Enter: after closing, the same row is selected, no task completed, no form opened,
    the URL unchanged.
  - `other dialog blocks chord @wide`: with `#dialog` open on a form, the chord leaves `#palette`
    closed and the form open with its typed text, and its `keydown` is `defaultPrevented`.
  - `confirm blocks chord @wide`: with `#confirm` open (a trash's confirm), the chord leaves
    `#palette` closed and the confirm open.
  - `control @wide`, `control @phone`: a `button` named "Search" is visible on a list page without
    opening the drawer (at phone: 44 px or taller); a click (wide) or a tap (phone) opens the
    palette.
  - `control after sidebar scroll @wide`: with enough projects seeded that the sidebar scrolls,
    scroll it to its end: the "Search" button is still inside the viewport and opens the palette.
  - `control over task sheet @phone`: with a task's sheet open (`/t/<id>`), a visible "Search"
    button inside the sheet opens the palette by tap.
  - `full screen @phone`: the open palette's rectangle is the viewport's (0, 0, 393, 852); the box
    sits in the top 120 px; the close button and box are 44 px or taller; `scrollWidth` ≤
    `innerWidth` for the page and for the dialog.
  - `hint @wide`, `hint @phone`: with the box empty and with only spaces, `#palette-status`
    (`role=status`) reads `Search tasks, projects, people, teams and comments · ` plus `⌘K` when
    `navigator.platform` is Apple's, else `Ctrl+K`; no `role=option` shows.
  - `opens empty @wide`: type, close, reopen: the box is empty and the hint shows.
- [x] Then the goldens commit: the four `*-full` goldens rewritten (the shell's new markup), alone.
- **Build note (amendment):** the goldens commit rewrites ten goldens, not four: the six full
  pages (`mine-full`, `project-list-full`, `team-full`, `person-full`, `task-full`,
  `task-full-mine`) for the shell's dialog and controls, and the four pane fragments
  (`add-home-mine`, `remove-home-mine`, `restore`, `restore-mine`) for the sheet bar's Search
  control (PLAN § 5's risk on `task_detail.html`). Every hunk adds the palette's markup.
  `cairn.js` is unchanged: opening closes an open drawer through its scrim, the drawer's own
  close. On this branch the smoke runs the palette as step 16; the docs name it by module
  and say "every step" where they counted steps.
- **Verify:** the frontmatter's `verify:` (lint, format, spec ids, the docs greps, the port in
  `AGENTS.md` and the module, the suite, `tests/test_pwa.py` (the script is in `SHELL`) and the
  rights and goldens files, the frozen gate's P3 labels, the smoke last).
- **Touches:** `src/cairn/web/templates/layouts/app.html`, `components/sidebar.html`,
  `components/task_detail.html`, `base.html`, `src/cairn/web/static/js/palette.js`,
  `src/cairn/web/static/js/cairn.js`, `src/cairn/web/static/css/cairn.css`,
  `src/cairn/web/assets.py`, `tests/browser/palette.py`, `tests/browser/smoke.py`, `AGENTS.md`,
  `README.md`, `docs/architecture.md`, `tests/golden/rows/*-full.*`.

## Phase P4 — Results as you type, and going to one
**Satisfies:** R2, R3, R4, R5, R7, R8, R9, R14 · **Depends on:** P3
**Goal:** Typing shows the search's results for exactly the current text; the keys, a click or a
tap open one at its URL with history pushed; a failure says so and tries again.

- [x] `palette.js`: typing (80 ms, blank → hint, the 1,024 code-point cut, abort, `fetch` with
  `HX-Request` and `redirect: "manual"`, accept only a 200 `[data-palette]` whose `data-q` is the
  text sent and the box's current text), rendering, the status line (`Nothing found.`,
  `Search isn't available right now.`), the highlight (first, Down/Up, stop at the ends,
  `aria-selected`, `aria-activedescendant`, `aria-expanded`, scrolled into view), Enter only on
  current results, opening (`htmx.ajax` with `push`; `#pane` for task and comment, `#view` for the
  rest; modified clicks left alone), the previous results inert and `aria-busy` while an answer is
  pending, Enter held with its text until that text's answer renders, `pointerdown` kept off the
  box on options. "More" options are highlightable; choosing one is P6's.
- [x] Labels this phase owes:
  - `results match search @wide` (Ada and Bo), `results match search @phone` (Bo): for three
    texts, the headings in order and each group's option hrefs in order equal `search_for`'s
    answer for that person and text, computed in-process on the step's database.
  - `result details @wide`: a task's home names and "Done"; a comment's task title and author; a
    person's username, and the email only in Ada's palette; a project's "Archived" and "Private".
  - `marks @wide`: for `bud rev`-style text, every `<mark>`'s text is a word the searched words
    start, and every such word in a title or excerpt is inside a `<mark>`.
  - `literal text @wide`: the seeded title holding `<b>` and `**` shows those characters
    (`textContent` equals the stored title), and there is no `b` or `strong` element in the
    option.
  - `nothing found @wide`: a text that matches nothing shows `Nothing found.` in
    `#palette-status`, and no `role=group`.
  - `late answer dropped @wide`: `page.route` holds every `/palette` answer for text A. Type A,
    wait until A's request has gone out, then type to B (a text whose answer differs from A's)
    and let B's answer through; then release A's. The request log shows both A's and B's
    requests; the listbox shows B's options and its fragment's `data-q` is B, after A's release
    too.
  - `stale results inert @wide`: with A's results shown, hold B's answer and change the text to
    B: the listbox is `aria-busy="true"`; a click on one of A's options leaves the URL, the
    history length and the palette unchanged.
  - `enter waits for current text @wide`: hold B's answer, press Enter: the URL and history length
    are unchanged and the palette stays open while it is held; release it: the browser is at B's
    first result's `url`. Then, holding C's answer, press Enter and change the text to D before
    releasing: nothing opens for C.
  - `long text @wide`: a pasted text whose 1,024-character boundary decides the answer (a matching
    word, padding to 1,030 characters, then a word that matches nothing): the check first asserts
    that `search_for` on its first 1,024 code points differs from `search_for` on the whole
    text, then that the shown options equal the first, with no failure line.
  - `highlight moves and stops @wide`: the first option is highlighted; Down walks every option in
    document order (a "more" option included) and stays on the last; Up walks back and stays on
    the first; at each step exactly one option has `aria-selected="true"`, the box's
    `aria-activedescendant` is its id, and it is within the listbox's visible rectangle.
  - `aria combobox @wide`: the box has `role=combobox`, `aria-controls` = the `role=listbox`'s id,
    `aria-expanded` true with results and false without; every option is inside a `role=group`
    whose `aria-labelledby` names its heading's text; `#palette-status` is a polite live region.
  - `results are links @wide`: every result option is an `a` whose `href` is the search's `url`;
    "more" options are not links.
  - `open by click @wide`: a plain click on a result opens it (as below) and the palette closes.
  - `open task @wide`, `open project @wide`, `open person @wide`, `open team @wide`,
    `open comment @wide`: Enter on each kind's highlighted result opens it: the palette closes;
    `location.pathname` (and hash, for a comment) is the result's `url`; the history length grew
    by one; the pane shows that task (task, comment), or the view shows that project, person or
    team page; focus isn't returned to the element that had it before opening.
  - `back returns @wide`, `back returns @phone`: after opening a result, Back shows the page the
    palette was opened on (its URL and its view's heading).
  - `open by tap @phone`: a tap on a result opens it as above.
  - `person page @phone`: a person result opens their page: name, teams, rows 44 px or taller,
    no sideways scroll.
  - `results scroll inside @phone`: with more options than fit, a touch swipe (or wheel) over the
    listbox moves its `scrollTop`, and `#view`'s, `#pane`'s and the document's scroll positions
    don't change.
  - `first result high @phone`: the first option's top edge is less than 426 px.
  - `targets 44px @phone`: every option, the close button and the box are 44 px or taller.
  - `no sideways @phone`: with results that include the seeded 200-character unbroken title (and,
    as Ada, the unbroken email), `scrollWidth` ≤ `innerWidth` for the page, and ≤ `clientWidth`
    for the dialog and the listbox.
  - `unavailable offline @wide`: with the route aborted (`page.route(..., abort)`), typing shows
    `Search isn't available right now.`, the box keeps its text.
  - `unavailable signed out @wide`: with the session cookie cleared, typing shows the same line,
    the page stays put (no navigation to `/login`), the text is kept.
  - `unavailable server error @wide`: with the route fulfilled as a 500, the same line, the text
    kept.
  - `retry on change @wide`: after a failure, with the route restored (and signed in again), the
    next change shows results.
- **Build note (amendment):** `long text @wide` can't first assert that `search_for` on the
  first 1,024 code points differs from `search_for` on the whole text: since search's
  remediation, `words()` makes that cut itself, so the two are always equal. The check shows the
  boundary deciding instead: the whole text's two words alone (`lantern zzqq`) answer nothing,
  while the pasted text answers what `lantern` does, and the palette shows exactly that. The
  listbox carries the shown answer's `data-q` (the fragment's root is not kept), which is what
  `late answer dropped` reads. The seed's sidebar projects are `Lantern committee NN` and its
  comments `Lantern note N`, so one word fills the phone's results across three kinds.
- **Verify:** the frontmatter's `verify:` (lint, format, spec ids, the suite, the palette, people
  and PWA tests, the frozen gate's P3 and P4 labels, the smoke last).
- **Touches:** `src/cairn/web/static/js/palette.js`, `src/cairn/web/static/css/cairn.css`,
  `tests/browser/palette.py`.

**Remediation, review cycle 1 (2026-12-02, R1): O1, ruled fix now** (`REVIEW.md` → O1).
- [x] `palette.js`: a modified click on a busy list no longer falls through to the link's own
  action; the click handler checks busy before passing a modified click to the link, and an
  `auxclick` handler stops a middle click while busy (a middle click fires no `click`). Plain
  clicks and Enter are unchanged.
- [x] `stale results inert @wide` gains one Ctrl/Cmd+click on a stale option, and asserts no new
  tab opened. Red on the reviewed `palette.js` (that assert), green here; a probe with a middle
  click added was red on a `click`-only guard and green with the `auxclick` handler (from the
  worktree's ignored scratch, not committed).
- **Verify:** the R1 gate above, run once for both fixes.

## Phase P5 — A comment result lands on its comment
**Satisfies:** R10 · **Depends on:** P4
**Goal:** `/t/<task>#comment-<id>`, opened from the palette or loaded directly, shows the comment in
the pane's view with a mark the others don't carry, until the pane shows another task.

- [x] `cairn.js`: the mark keeper (PLAN § 2, "The comment anchor"), from `htmx.onLoad` and
  `htmx:afterSettle`. `cairn.css`: `.comment--target` (visible in both schemes) and the phone's
  `scroll-margin-top` under the sheet's bar.
- [x] Labels this phase owes:
  - `comment in view @wide`, `comment in view @phone`: opened from the palette, the target
    comment's top is inside the pane's visible rectangle and below the sheet's sticky bar on the
    phone (the seeded task has enough comments that the target is out of view at the top).
  - `comment in view on load @wide`, `comment in view on load @phone`: the same by loading the URL
    directly.
  - `one comment marked @wide`: exactly one `.comment` carries the mark class, the target, and its
    computed background differs from an unmarked comment's.
  - `mark kept on redraw @wide`: adding a comment to the marked task (which redraws the comments
    block) keeps the mark on the target and on no other.
  - `mark ends with task @wide`: opening another task in the pane leaves no comment marked.
  - `deleted comment @wide`: loading `/t/<task>#comment-<deleted id>` opens the task's pane, no
    comment marked, no page error and no toast.
- **Build note (amendment):** the mark keeper remembers nothing: each run reads the pair from
  the URL and marks the comment only while the pane shows that task. The URL moves on whenever
  the pane opens another task, so "forgotten when the pane shows another task" holds without a
  stored pair.
- **Verify:** the frontmatter's `verify:` (lint, format, spec ids, the suite, the frozen gate's
  P3–P5 labels, the smoke last).
- **Touches:** `src/cairn/web/static/js/cairn.js`, `src/cairn/web/static/css/cairn.css`,
  `tests/browser/palette.py`.

## Phase P6 — The rest of a kind, and the cycle's close
**Satisfies:** R6 · **Depends on:** P5
**Goal:** A group with more ends with an item that shows that kind alone, a page at a time to its
end, with a way back; and the cycle's standing last-phase items.

- [x] `palette.js`: kind mode (PLAN § 2, "The rest of a kind"): `kind=` fetch, `data-next`
  paging on the highlight reaching the end, the scroll nearing it, or a page that doesn't fill the
  list; paging state owned by the answer's `q` and `kind` and reset by each first page; duplicate
  ids skipped; a 400 ends paging quietly; any other failure writes R14's line and retries;
  "All results"; a text change fetching the kind's first page; an empty first page shows
  `Nothing found.` with no heading.
- [x] Labels this phase owes:
  - `more item @wide`: a group ends with a "more" option exactly when the search says more exist
    (a word matching more than 5 tasks, and one matching fewer).
  - `one kind in order @wide`: choosing the tasks' "more" (Enter) shows one group of tasks whose
    hrefs, after paging to the end, equal the concatenation of `search_for`'s one-kind pages, in
    order, with no repeats, and no other kind.
  - `pages by highlight @wide`: holding Down past the 20th option loads the next page.
  - `pages by scroll @phone`: tapping the "more" option and scrolling the listbox to its end loads
    the next page.
  - `all kinds again @wide`: "All results" shows the grouped answer for the same text.
  - `retype in one kind @wide`: changing the text in kind mode shows that kind's first page for
    the new text (it equals `search_for`'s first page).
  - `paging ends @wide`: after the page with no `data-next`, reaching the end again sends no
    request (the request log).
  - `no page-token error @wide`: with the route answering 400 to a cursor request, paging stops,
    and no error line, toast or text from the 400 shows.
  - `paging failure shown @wide`: with the route aborting a cursor request, `Search isn't
    available right now.` shows and the shown options stay; with the route restored, reaching the
    end again loads the page.
  - `nothing found in one kind @wide`: in kind mode, a text whose kind finds nothing shows
    `Nothing found.` and no heading.
- [x] `tests/test_palette.py`: anything kind mode needs server-side beyond P2's paging test.
- [x] `README.md`: the palette (Cmd/Ctrl+K and the control) and the person page among what Cairn
  has; the smoke line names the palette step.
- [x] **Standing: the deferral ledger.** Walk every phase body above and every build amendment for
  "do not fix here", "known limitation", "left as a follow-up", "deferred" and "seed" in prose and
  list items (never headings, never the factory's own amendment or triage lines); each such item
  has an `issues/<slug>.md` (from the `ISSUE.md` template, `status: unshaped`, `lane: public`) and a
  `ROADMAP.md` entry pointing at it. The plan filed none.
- [x] **Standing: suite time.** Report the suite's time and the smoke's (and the palette step's
  alone) against `main`, back to back on one host, in this phase's record.
- [x] **For a human (no gate can see these):** on a real phone, the palette with the on-screen
  keyboard up (the results above it), a tap on a result with the keyboard up, and the safe areas
  on a notched screen; Cmd+K on a Mac in
  Safari and Firefox; a screen reader on the hint, the nothing-found line and the highlighted
  option; the comment mark in both schemes.
- **Build note:** `tests/test_palette.py` needed nothing more: kind mode reads only what P2's
  paging, empty-kind and stale-cursor tests already pin (`data-kind`, `data-next`, the bare 400).
  The deferral ledger walked every phase body and amendment: each "seed" is the smoke's test
  data, and nothing was deferred, so no issue is filed. Suite time, back to back on one host
  (2026-12-02): this branch 789 tests in 131.6 s; `main` (f05b1b5, which has moved on with more
  tests) 832 in 139.7 s. The smoke under the lock: this branch 16 steps in 2 m 50 s, the
  palette's step 39.9 s of it; `main` 16 steps in 2 m 24 s. The checks for a human above stand
  as written; no gate saw them.
- **Build note (amendment): Fit to main.** Rebased from search's pre-squash tip onto `main`
  with search and subtask rows merged. `tasks.py`: `main`'s new `IS_MINE` kept, and its
  `TEAM_TASKS` (unchanged since) built by `_open_tasks` as before. Subtask rows' smoke took step
  16, so the palette's step is now 17 (`Smoke.step17`, port 8797 beside subtasks' 8796); the
  smoke's docstring and `README.md` number it 17, `AGENTS.md` says the smoke binds 8791–8797,
  and `docs/architecture.md` lists the palette's command beside subtasks'. No verify or gate
  reads a step number or count, so none changes. One golden re-recorded, subtask rows'
  `trash-subtask.uma` (a pane fragment): it draws `task_detail.html`, which now carries the
  sheet bar's Search control; the hunk only adds that button. The person page's goldens are
  unchanged: subtask rows changed nothing those rows draw.
- **Verify:** the frontmatter's `verify:` (lint, format, spec ids, the README greps, the suite,
  the palette tests, the frozen gate's every label, the smoke last).
- **Touches:** `src/cairn/web/static/js/palette.js`, `src/cairn/web/static/css/cairn.css`,
  `tests/browser/palette.py`, `tests/test_palette.py`, `README.md`, and any `issues/` +
  `ROADMAP.md` pair the ledger finds.

**Remediation, review cycle 1 (2026-12-02, R1): O2's seed.** The ledger's "no issue is filed"
above was true at P6; R1 files one: [`issues/palette-on-error-pages.md`](../../issues/palette-on-error-pages.md),
with its `ROADMAP.md` entry under Part III, from review cycle 1's O2 (the palette on a
signed-in person's bare 403/404 pages).

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and
   report.
</content>
</invoke>
