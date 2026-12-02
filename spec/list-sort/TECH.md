---
slug: list-sort
title: Sort the list, and remember each person's view
kind: feature
appetite: big
status: in_review
branch: feature/list-sort
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: The store, the order and the API pair
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R12
  - R13
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && grep -q ''sorting'' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_sort.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P2
  name: The list page, its control and its routes
  status: done
  satisfies:
  - R2
  - R5
  - R6
  - R7
  - R8
  - R9
  - R10
  - R11
  - R14
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && grep -q ''sorting'' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_view.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P3
  name: The browser smoke at desktop and phone widths
  status: done
  satisfies:
  - R6
  - R7
  - R8
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && grep -q ''sorting'' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke'
review:
  last_reviewed_commit: 50f027b
  verdict: changes-requested
  blocked_reason: N1 picker edge creep; N2 short-name touch pin; N3 cosmetic
  cycle: 3
---

# TECH.md — Sort the list, and remember each person's view

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/list-sort/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work. Any phase touching the
  profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the
  calling shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (1, 2, 3, 7,
  8, 9 and § Conventions; PLAN § 3); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
  The previous cycle on `main` carried no other project-level last-phase item.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- **Before P1:** the branch is rebased onto the cycles that landed before it (`field-library-activity`,
  `mcp-field-tools`, `rights-before-render`, `team-field`). Read what landed where PLAN § 5 names
  queue drift: `http.settle`'s final form, the team field's value attribute, `list_tasks` as
  `mcp-field-tools` left it, and the next free migration number.
  - *Amended 2026-12-01 (P1 build):* by the cycle's order of work, P1 is built on the plan's base and
    the rebase comes before P2 instead, once `refactor/rights-before-render` and
    `feature/mcp-field-tools` have landed. What P1 can't do before it moves to P2 (below).
- Each new test says in its docstring what it pins, and fails on the base by its assertion (or by
  importing a module the base lacks) unless PLAN § 6 marks it a pin.

---

## Phase P1 — The store, the order and the API pair
**Satisfies:** R1, R2, R3, R4, R5, R12, R13 · **Depends on:** —
**Goal:** the view-settings store exists and the upgrade moves nothing; one ordering function
sorts a project's tasks by every R1 key; `/api/v1` and `list_tasks` take `sort` and default to
the caller's view. Observable through the API and the MCP before any page changes.

- [x] `src/cairn/db/migrations/008_view_settings.sql` exactly as PLAN § 2 gives it (the next free
      number if the queue left a gap; the file name ends `_view_settings.sql`). Additive only.
      *Amended 2026-12-01:* built as `006_view_settings.sql` (header "version 6"), the next free
      number on the un-rebased tree: `migrate.available()` refuses a gap, so `008` on a tree that
      ends at `005` fails every database fixture. The rebase renames it (P2's first item).
- [x] `src/cairn/db/views.py`: `VIEW_KEYS`, `View`, `effective`, `set_own`, `drop_own`, `reset`,
      `default`, `set_default` (PLAN § 2 → The store). Module docstring says the two kinds of key
      and points to the extension rule.
- [x] `src/cairn/db/ordering.py`: `Sort` (`MANUAL`, canonical `str`), `parse`, `resolve`,
      `current` (the one helper that turns stored values into the sort a person sees: own, else
      default, else manual, a stale value falling through; PLAN deviation row 3) and `ordered`,
      with the per-key comparison of PLAN § 2's table, the team field case as `team-field`
      landed it, empty values last both ways, ties in incoming (manual) order both ways.
      *Amended 2026-12-01:* every case but the team field's, which hasn't landed on this tree;
      it moves to P2, after the rebase. An unknown field type raises rather than sorting as
      empty, and the R1 fixture's `VALUES_BY_TYPE` walks `fields.TYPES`, so a type with no case
      fails the suite.
- [x] `src/cairn/db/tasks.py`: `t.start_date, t.created_at` join `_ROW_COLUMNS`. `LIST_QUERY`'s
      order and `tests/test_projects.py`'s EXPLAIN check unchanged.
- [x] `src/cairn/web/api/read.py`: `project_tasks` takes `sort: FromQuery[str | None] = None`;
      `tasks_of_project(…, sort=None)` parses a given sort after `project_or_404` (the
      `tasks.Invalid` sentence `sort: "<as sent>" isn't one of this list's sorts.`), else takes
      `ordering.current` for the caller; never stores a given sort; orders, then keeps its
      section-rank sort. Nothing else in the file; `ROUTES` untouched.
- [x] `src/cairn/web/mcp.py`: `list_tasks` gains `sort` (inline `Annotated` with a description
      listing every form and the default), passed on. Only that tool's signature, docstring and
      call; `INSTRUCTIONS` and the aliases untouched; still `read_only=True`.
- [x] Docs, same commit: `docs/api.md` (the `GET /projects/{id}/tasks` row and one paragraph after
      the task shape: the forms, the default, ties in manual order within sections, the 400);
      `docs/mcp.md` (the `list_tasks` row, pointing to `docs/api.md`); `docs/architecture.md`'s
      map gains `views.py` and `ordering.py`.
- [x] `tests/test_list_sort.py`: the P1 tests of PLAN § 6 (R1–R5, the Q2 ties, R12, R13, R14's
      API half), fixtures with a manual order that differs from every sort and, for ties, from id
      and creation order. (The team field's R2 case moves to P2 with its code.)
- [x] *Added 2026-12-01 (review cycle 2 remediation, F7; P1, P2 and P3 reopened):* a fixture
      of five completed tasks in which every key ranks them differently, both ways, and
      differently from the order they were made and dragged in (`SPREAD`; the test checks the
      fixture says so). Two were made in the same second and keep their dragged order both
      ways; the first made was finished last. Each key's sort, both ways, gives its own order.
      The three surviving mutants (start sorted by due, completed by created, created by id)
      are red under it; each survived the whole suite on `7066d17`.
      Gate retuned, adding P3's steps (the id grep, the smoke) to this phase's own. One run on
      the final tree of P3's gate as TECH states it, plus `uv run pytest tests/test_list_sort.py
      tests/test_list_view.py tests/test_editing.py`, stands in for P1's, P2's and P3's gates.
- **Verify:** `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && grep -q 'sorting' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_sort.py && uv run pytest && uv run python -m tests.browser.smoke`.
- **Touches:** `src/cairn/db/migrations/`, `src/cairn/db/views.py`, `src/cairn/db/ordering.py`,
  `src/cairn/db/tasks.py`, `src/cairn/web/api/read.py`, `src/cairn/web/mcp.py`, `docs/api.md`,
  `docs/mcp.md`, `docs/architecture.md`, `tests/test_list_sort.py`.

## Phase P2 — The list page, its control and its routes
**Satisfies:** R5, R6, R7, R8, R9, R10, R11, R14 · **Depends on:** P1
**Goal:** the list reads each person's view and sorts; the header control, the column buttons,
drag off while sorted, and the three view routes, with the rights and the activity row R9–R11
ask for.

- [x] *Added 2026-12-01 (P1 build), first, on the rebased tree:* rename
      `src/cairn/db/migrations/006_view_settings.sql` to the number after the migrations that
      landed (`008` if `006_field_activity` and `007` from `team-field` did) and its header's
      "version" with it; the upgrade test finds it by name. `ordering._field_key` gains the team
      field case (by the team's name, `casefold()`, from the value attribute `team-field`
      landed), `VALUES_BY_TYPE` in `tests/test_list_sort.py` gains its values, and the R2 names
      test (`test_names_ignore_letter_case`) a team-field case. Until then the suite fails on
      the new type (`KeyError` in the R1 fixture), by design.
      *Amended 2026-12-01 (P2 build):* the branch was rebased onto `refactor/rights-before-render`,
      on `main` with `field-library-activity` (`006_field_activity.sql`); `team-field` hasn't
      landed. So the migration is `007_view_settings.sql` (header "version 7"), and
      `tests/test_field_activity.py`'s upgrade test now runs the upgrade to version 6 alone
      (it applied every later migration and asserted only `006` ran, so any `007` broke it).
      `team-field` also has a `007`: whichever of the two lands second renumbers at its rebase.
      The team field's sort case and its test move to whichever of `team-field` and this cycle
      lands second, since this tree has no `team` type: the per-type keys are one table now,
      `ordering.FIELD_KEYS`, so that case is one entry there, its values one row of
      `VALUES_BY_TYPE` and one case of `test_names_ignore_letter_case`.
- [x] `routes/projects.py`: `list_context` takes `ordering.current`, orders (values read first),
      groups; adds `sort`, `sort_own`, `list_sorted` and the chooser's entries.
- [x] `routes/views.py` (new, added to the routes package's `ROUTES`): `current_list`, moved from
      `fields._list` (`fields.py` imports it), and `POST /p/{id}/view`, `/p/{id}/view/reset`,
      `/p/{id}/view/default` per PLAN § 2 → The list page: `project_or_404` first;
      `/view/default` asks `editing.require(…, Action.PROJECT, "its default view")` before
      reading its body, then one write with `views.set_default`, `activity.project(…, "sort",
      before, after)` and the acting editor's `views.drop_own(…, ["sort"])`, scoped to that
      editor's user id.
- [x] `routes/tasks.py`: `row_context` and `add_task` pass `list_sorted` from `ordering.current`
      for the row's project, so every path that draws a project row alone (PLAN § 2 → Redrawn
      rows) draws no grip while sorted.
- [x] Templates: `components/view_control.html` (new); `projects/list.html` (the control after
      the pills, `data-sorted` on `.list`, the head's `.list__sort` buttons with the arrow, the
      field chevron as its own `popovertarget="col-<id>"` button, `<span class="list__col-name">`
      kept as it is); `components/section.html` (no `data-sortable-tasks` while sorted);
      `components/task_row.html` (`may_move` gains `and not list_sorted`). The chooser: keys post
      `<key>:asc`; "Ascending", "Descending", "Clear sort" only while sorted; "Reset" while the
      person has an own sort; "Make this the project's view" for every editor, always, and for
      no one else. Rights only from the page's settled answers (PLAN § 2: no new target, no read
      during render).
- [x] `static/css/cairn.css`: the control, the wrapping header below 720 px, the head's sort
      buttons and arrow, 44 px targets for the head's sort buttons and chevrons under
      `(pointer: coarse)`, the grip fallback (`visibility: hidden`, never `display: none`).
- [x] `tests/test_editing.py`: `ALLOWED` gains the two personal routes, its comment gains "your
      own view of a project"; the walk's form gains `"sort": "due:asc"`; an assertion that
      `("POST", "/p/{project_id:int}/view/default")` is in `checked`; `edit_controls`' `hx-post`
      exemption widens to exactly `hx-post="/p/\d+/view(/reset)?"`, anchored at the closing
      quote so `/view/default` still counts (PLAN deviation row 5);
      `test_a_non_editor_reads_plain_text` gives its view-only person an own sort first.
- [x] `tests/test_list_view.py`: the P2 tests of PLAN § 6 (R5 pin, R6–R11, R14).
      *Amended 2026-12-01 (P2 build):* "add and remove a home" and "a field value" redraw no
      row of a project's list (a pane, a My Tasks row, a cell), so they can't be paired with a
      grip under the manual order; a test of their own shows they draw no row at all under a
      sort. "update from the row" is the same (`hx-swap="none"`).
- [x] `rights-before-render`'s HTML pins: rewrite them with the pin's own switch, read the diff,
      and say in the commit body which changes are expected (the header's control, the column
      buttons). A change anywhere else is a finding: stop and fix it, never rewrite past it.
      *Amended 2026-12-01 (P2 build):* five goldens change (the three project lists, the full
      list page and the task opened beside it), only in the header and the column head; they
      are rewritten in a commit of their own, after this phase's, as `AGENTS.md` § Invariants 9
      asks.
- [x] `AGENTS.md` § Invariants 2 gains one bullet: a person's own view of a project needs only
      visibility, writes no activity, and its routes are in the walk's allow-list for that
      reason; a project's default view is a project change. `docs/architecture.md`'s Editing or
      Activity paragraph points to it, and `README.md`'s feature paragraph names sorting a list,
      remembered per person, in the same commit.
- [x] *Added 2026-12-01 (review cycle 1 remediation, F1–F4; P2 and P3 reopened):*
      - F1: no R, P or Q id in `src/` or `tests/`. `tests/test_list_view.py`'s section headers
        name the behaviour they cover; the gate now greps for any such id
        (`! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests`), red on `a43a9c6` (8 hits), green on
        `main`.
      - F2 (R8, the foreman's ruling): from the manual order the chooser offers each key both
        ways, a row with an ↑ and a ↓ button posting `<key>:asc` and `<key>:desc` to the same
        route, 44 × 44 px under a coarse pointer or below 720 px; while sorted it keeps the key
        items and "Ascending", "Descending" and "Clear sort". Rights unchanged. The five goldens
        change in the chooser alone and are rewritten in a commit of their own.
      - F3, F4: pins on the page. Reset drops only that person's sort on that project (another
        person's on it, theirs on another project, kept); the page keeps tied and empty rows in
        their dragged order, both ways, in a section and in the loose block.
      - Gate retuned, adding: this phase's own steps plus P3's (the smoke) and the id grep. One
        run of P2's gate on the final tree stands in for P3's, whose steps it contains.
- [x] *Added 2026-12-01 (review cycle 2 remediation, F5, F6, F8; P1, P2 and P3 reopened):*
      - F5 (R7): every column name in the head takes clicks only within its own column's track,
        for every viewer, at every width, with names up to a field name's 60 characters. A
        number column's name no longer shrink-wraps at the end of its track
        (`justify-self: end`, which let a long name grow leftwards over the earlier columns);
        its column fills the track and draws the name at its end, cut short by an ellipsis like
        every other. Under a coarse pointer, where the head's buttons get a 44 px ring, a sort
        button is at least 44 px wide and a chevron wide enough that its ring ends in the gap:
        a long text field's chevron ring had reached 6 px into the add-field column.
      - F6 (R8): every chooser row keeps both direction buttons inside the visible menu. A
        picker is one column as wide as its menu (`minmax(0, 1fr)`, not an `auto` track sized
        to its longest name), so a long name ends in an ellipsis and never pushes the buttons
        out. Every picker takes the rule; none had a reason to scroll sideways.
      - F8 (R11): a non-editor posting a valid sort, one that isn't a sort, or none at all to
        `/view/default` gets the same 403 naming the rule, and nothing changes. The mutant
        that reads the sort before asking the rule is red under it.
      - The templates don't change, so the goldens don't.
- [x] *Added 2026-12-01 (review cycle 3 remediation, N1 and N3; P2 and P3 reopened):*
      - N1: a popover is as wide as its choices, between its 200 and 280 px limits, wherever it
        opens (`.pop { width: max-content }`). F6's one-column picker (`minmax(0, 1fr)`) took the
        menu's smallest width to nothing, so its width followed the room left of where it stood:
        by the window's right edge a value picker opened squeezed against the edge, and each
        `place()` (every scroll) moved it 8 px left and widened it. Now `place()` measures the
        same width each time and gives the same box: 262 and 280 px wide, 8 px from the edge, as
        on `main`. The picker keeps its one column, so a long name still ends in an ellipsis
        inside the 280 px cap and F6 stays closed. `cairn.js` doesn't change. Every popover
        takes the rule (a value's picker, a column's menu, the sort chooser); none had a reason
        to take its width from where it opened.
      - N3: a number column's sort button draws its name at its own end (`justify-content:
        flex-end`), so under a coarse pointer, where the button is at least 44 px wide, a short
        number name sits at its column's end like a long one.
      - The templates don't change, so the goldens don't.
- **Verify:** `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && grep -q 'sorting' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_view.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke`.
- **Touches:** `src/cairn/web/routes/projects.py`, `src/cairn/web/routes/views.py`,
  `src/cairn/web/routes/__init__.py`, `src/cairn/web/routes/fields.py`,
  `src/cairn/web/routes/tasks.py`, `src/cairn/web/templates/projects/list.html`,
  `src/cairn/web/templates/components/{view_control,section,task_row}.html`,
  `src/cairn/web/static/css/cairn.css`, `tests/test_editing.py`, `tests/test_list_view.py`, the
  HTML pins, `AGENTS.md`, `docs/architecture.md`, `README.md`.

## Phase P3 — The browser smoke at desktop and phone widths
**Satisfies:** R6, R7, R8 · **Depends on:** P2
**Goal:** the sort works in a real browser at both widths, and the PR's screenshots exist.

- [x] `tests/browser/sorting.py` (new), smoke step 14 on 127.0.0.1:8794 with its own data
      directory, seeded like step 10 (a due order that differs from the manual one). Steps, named
      in its output:
      - desktop 1440 × 960: `sort-by-due-via-control`, `header-click-reverses`,
        `drag-off-while-sorted` (a DOM count of zero `.task-row__grip`, `Sortable.get` null on
        every `.rows`, section grips kept, a completed row redrawn without a grip),
        `column-menu-still-opens` (an editor's chevron opens the field's menu; a click on its
        name sorts), `per-person`, `clear-to-manual` (the order from before, grips back),
        `make-default` and `reset`;
      - phone 375 × 812, touch: `phone-control` (the control at least 44 × 44 px, no sideways
        scroll with a long project name and a sort on a long-named field, due date sorts the
        rows, zero grips in the DOM), `phone-clear-to-manual`.
- [x] `tests/browser/smoke.py` runs it as step 14 (its docstring's step count and ports);
      `AGENTS.md` § Commands says steps 1–14 and ports 8791–8794, in the same commit.
- [x] `--shots`: `sort-desk-light`, `sort-desk-dark`, `sort-phone-light`, `sort-phone-dark`: a
      sectioned list sorted by due date, for the PR's question.
- [x] Human checklist (no gate sees these): the four screenshots read well (the control's label,
      the arrow, the wrapped header at phone width) in both themes; the chooser is usable with a
      thumb; § Invariants 2's new bullet reads plainly beside `docs/architecture.md`.
      *Amended 2026-12-01 (P3 build):* prepared, not judged: the four screenshots are made for
      the PR's question, and the reading is the maintainer's there.
- [x] Deferral ledger: walk P1–P3's bodies and commit bodies (after the plan's last commit) for
      "do not fix here", "known limitation", "left as a follow-up" and the like; each has an
      `issues/{slug}.md` from the `ISSUE.md` template and a `ROADMAP.md` entry. None is planned.
      *Walked 2026-12-01 (P3 build):* no deferral. Two hand-offs to whichever of this cycle and
      `team-field` lands second are merge obligations the suite enforces, not deferred work:
      the migration number (`migrate.available()` refuses a repeated one, so every database
      fixture fails) and the team field's sort case (`test_list_sort.py`'s R1 fixture walks
      `fields.TYPES`, and `ordering.FIELD_KEYS` raises for a type with no entry).
- [x] *Added 2026-12-01 (review cycle 1 remediation, F2):* step 14 picks a sort from the
      manual order by its direction button; the phone check taps "Due date, descending" straight
      from the manual order, after measuring every direction button at 44 × 44 px
      (`phone-descending-from-manual`). The gate gains F1's id grep. The first gate run was
      red on that new check alone: it measured the menu while it was still growing in from 98 %
      (44 × 0.98 = 43.1 px). Recorded as an attempt; the check now waits for the menu's
      animation, and the gate was re-run from the start, green. Without the rule that sizes the
      buttons, the check is red at 32 px.
- [x] *Added 2026-12-01 (review cycle 2 remediation, F5, F6):* the long-named project has two
      fields with 60-character names, a number right after the due date and a text after it.
      For Ada and for Bo, step 14 checks the head at 1440 and 800 px with a mouse and at
      1024 px with touch: a real click at the centre of each column name posts that column's
      sort; no head button's box enters another column's track; no point of a column's track,
      at five heights a pixel apart, reaches another column's button (rings included); and the
      long names are cut short. It checks the sort menu at 1440, 393 and 375 px: every ↑ and ↓
      lies inside the menu's visible box and is what `elementFromPoint` at its centre returns,
      read as the menu opens with no scrolling, then for a row below the menu's fold after
      scrolling the menu down only; the menu never scrolls sideways; the long names are cut
      short. Each person signs in once and every later context reuses the session, since
      sign-in allows ten tries in five minutes. On `7066d17`'s stylesheet all 18 checks are
      red; with the fix but without the coarse-pointer rule, the touch head check alone is red.
      Step 14 now takes about 30 s, up from about 11 s; the smoke stays inside CI's timeout.
- [x] *Added 2026-12-01 (review cycle 3 remediation, N1, N2 and N3):*
      - N2: a third project has five fields named in one to four letters, of both alignments
        (a number, a text, a number, a select, a person). For Ada and for Bo, at 1440, 1024 and
        800 px with touch, step 14 taps each column name at its centre and asserts the sort it
        posts, and checks the head as for the long names, each short name drawn whole. The long
        names' 1024 px touch check now taps too, rather than clicking.
      - N3: in every head step 14 checks, a number column's name ends where its sort button's
        content ends, and the column's last button (an editor's chevron, else the sort button)
        ends at its track's end.
      - N1: as Ada, at 1440 and 1024 px, step 14 opens the last column's person picker (it lists
        someone with a long name) and, on a fourth project whose only column is a select with a
        long choice, that picker. Each is as wide as the same menu with the whole window to its
        right, sits where `place()` puts it, 8 px from the window's edge, doesn't scroll
        sideways, and hasn't moved after each of three scroll events. The check first asserts
        the picker opens by the edge, so it can't pass with room to spare.
      - Each new check is red with the old rule planted on the fix, and green on it: without
        the popover's width rule (`50f027b`'s), the picker opens 216 px wide, 0 px from the
        edge, and three scrolls move it to 1216, 1208 and 1200 px; without the 44 px minimum on a
        sort button, 75 points of "I"'s column reach "Id"'s button; without the end alignment,
        "I" ends 28 px and "No." 10 px short of their buttons' ends. `50f027b`'s whole
        stylesheet is red; `7066d17`'s picker (an `auto` track) is still red on F6's check.
      - Step 14 alone now takes about 50 s, from 23 checks to 33; the smoke stays inside CI's
        timeout.
      - Gate: one run of P3's gate as TECH states it, plus `uv run pytest
        tests/test_list_view.py tests/test_editing.py`, stands in for P2's gate (which holds
        P3's steps and that run) and P3's.
        The first run was red at smoke step 1 (the sign-in page never came): another cycle's
        smoke had started on the same fixed ports while this run's pytest ran. Recorded as an
        attempt; the gate was re-run from the start with nothing else on those ports, green.
- **Verify:** `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && grep -q 'sorting' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke`
  (the profile's full verify).
- **Touches:** `tests/browser/sorting.py`, `tests/browser/smoke.py`, `AGENTS.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[feature]` commit; stop and report.
