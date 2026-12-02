# 04 — Tests, goldens, the smoke step, and what they cost

## Answers first

- **Module `tests/test_subtask_rows.py`** on `rights-before-render`'s `matrix(db)` (imported from
  `tests/test_row_html.py`), plus a `tree` fixture of its own. Leave `matrix` untouched so the
  golden rewrite shows HTML changes only.
- **Goldens:** rewrite once, in their own commit, at the end of the last phase that changes
  server HTML, adding this cycle's views as new `Case`s (so `test_row_rights`' R2 test covers
  them). Later phases gate on "no diff since that commit", found by subject.
- **Free pins:** My Tasks and team pages include the same `task_row.html` but must not change
  (non-goal), so every `mine*`, `team*`, `*-mine.*` golden and `rights.json` (R3: `editing.py`
  untouched) stays byte-identical across the cycle.
- **Smoke:** new `tests/browser/subtasks.py`, the step after section-groups' (likely **step 16,
  port 8796**: list-sort takes 14/8794, section-groups presumably 15/8795). Not inline in
  `smoke.py`, not in `step10.py`.
- **Cost:** pytest +5–9 s; smoke +15–25 s.

## 1. Harness conventions and the fixture world

- `conftest.Browser` carries CSRF; `htmx=True` sends `hx-request` (tests/conftest.py:59-85).
  People come from `users.create` with one shared hash (test_editing.py:36-52; the matrix uses a
  cheap argon2 hash, test_row_html.py:63). `sign_in` clears cookies and posts `/login`
  (test_projects.py:46-49); `make_project`/`make_editor`/`make_task` :52-73; `make_team`
  test_teams.py:46. Subtasks: `tasks.create(…, parent_id=…)` (test_editing.py:322). Columns:
  `fields.create` + `add_column` + `set_value` (:66-70) or the routes (test_fields.py:38-63).
- HTML is read with regex and string splits; there is no parser in the dev deps: `edit_controls`
  (test_editing.py:107-124), `main_part` (:127), a row cut by
  `split('id="task-N"')[1].split('<div class="task-row')[0]` (:195), `oob()`
  (test_projects.py:76), cells `id="fv-row-{task}-{field}"` (test_fields.py:119).
- **Build constraints that follow.** Keep `id="task-N"` on the row, and start the row with
  `<div class="task-row`. Neither the branch wrapper nor the "Add subtask…" row may use class
  `task-row`. Otherwise these all match it: the row splits, `step10.task_row`'s
  `.task-row:has(…)` (step10.py:200-205), and `j`/`k`'s `visibleRows()` (`#view .task-row`,
  cairn.js:37-39), so `j` would land on the add row.
- **Route walk** (test_editing.py:731-851). A new personal "expand" route goes in `ALLOWED`
  (:694-706) with list-sort's "your own view" reason, unless it rides `/p/{id}/view`.

**Matrix people for the needed cells:**

| Cell | Person |
|---|---|
| Editor | `uma` (by name), `ted` (by team) |
| View-only | `oz` |
| Subtask's own assignee who can't edit the parent | `ivy` (`child`, not `parent`; test_row_html.py:257-259) |
| Owning-team member | `tom` (Crew: `top_t`→`mid_t`→`leaf_t`) |
| Parent's assignee | `asa` |

**Matrix tasks already there:** `parent`→`child`, the sub-subtask `top_a`→`mid_a`→`leaf_a`,
`split` (another project), `hidden` (unseen), `MISSING`.

**`tree` adds:**

- Under `parent`: `child_b` (created later, due earlier), `child_c` (no due date), `done_sub`
  (completed) and `binned_sub` (trashed).
- `done_top`, completed, with an open `under_done`.
- A Garden parent with a subtask.
- Venue/Stage values on `child` and `leaf_t`.

Copy the `fixed_today` autouse fixture (test_row_html.py:86-89).

**Tests per R-ID.** Red on the base unless marked *pin*; about 30 functions, 35–40 items.

- **R1.** Chevron and count on rows with live subtasks; none on rows without, or whose only
  subtask is trashed. A chevron slot on every project-list row. Present for `oz`. *Pin:* none in
  My Tasks or the team page.
- **R2.** Expanded rows sit in `#kids-{parent}` after the parent, with assignee, due date and both
  `fv-row` cells. `aria-expanded` true/false, `aria-controls`. Collapse removes the rows; a fresh
  person starts collapsed.
- **R3.**
  - Per `asa`/`ivy`/`tom`/`uma`/`oz`: a subtask row's title input, `role="checkbox"` and cell
    inputs appear iff `editing.can_edit(sub, TASK)`; otherwise the `MARKS` (test_row_html.py:83).
  - No `grip` or `data-sortable` inside `.task-kids`.
  - *Pin:* a `from=row` refusal gives the pane's 403 words with `snapshot` unchanged, and an
    allowed edit logs as the pane does.
- **R4.** Complete, reopen, rename, add and trash, from the row and from the pane. The answer
  carries the parent row out of band with the new count, and the subtask's row (or its removal)
  only when the parent is expanded for that viewer.
- **R5.**
  - *Pin:* a subtask with its own `section_id` never shows as a top-level row.
  - `leaf_a` sits inside `#kids-{mid_a}` inside `#kids-{top_a}`, and `mid_a` carries its own
    chevron.
  - "Show completed" off hides `done_sub`, but the count still reads done/total.
  - `under_done` is not drawn.
  - Grouped: `child` stays under `parent`.
- **R6.** Due ascending gives `child_b`, `child`, `child_c`; due descending still puts empty
  dates last; manual gives oldest first.
- **R7.**
  - A second session for the same person sees the rows expanded; another person doesn't.
  - 404 for `hidden`, `MISSING` and the Garden task, with the store and `snapshot` unchanged.
  - Expanding writes no activity row; reset keeps `expanded`; a stale id is ignored.
- **R8.** Smoke only. Optional static pin: the chevron's 44 px rule in `cairn.css`'s coarse/narrow
  block.
- **R9.** Reuse `statements`/`counted`/`more_rows` from `tests/test_row_rights.py` (branch
  :119-214). Draw 2 and then 40 subtask rows under expanded parents, at mixed depths, as `ivy`
  and as `oz`. Rights statements are ≥1 and equal, and totals are equal. The same for the
  expansion answer.
- **R10.** The add row is present for `asa` on `parent` and `tom` on `top_t`, and absent for
  `ivy` on `parent` and for `oz`. Posting it draws the row and the count. *Pin:* the section's
  add row is unchanged (the `add-task.uma` golden).

## 2. Goldens

- **How the pin works.** Cases are at test_row_html.py:478-601 and `normalise` at :350-366. The
  test fails on a missing or unread golden (:618-623). Rewrite with
  `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py` (:20-23).
- **Which goldens change.** All project-list goldens and project-list fragments change (the
  chevron slot and the wrapper). `rights.json`, `mine*`, `team*`, `task-full-mine.*` and
  `*-mine.*` must not.
- **The rewrite commit.** Do it as the last commit of the phase that finishes the row, wrapper,
  out-of-band and add-subtask HTML; later phases touch JS, CSS and the smoke only. Subject e.g.
  `[feature] Rewrite row goldens for subtask rows`. It adds these `Case`s:
  - `project-list-expanded.{tom,ivy,oz}` (`prepare` sets `expanded`)
  - `expand.tom`
  - `complete-subtask-row.ivy`
  - `add-subtask-row.asa`
  - `field-value-subrow.tom`

  The commit body lists the expected changes. As list-sort's TECH puts it: a change elsewhere is
  a finding, never rewritten past.
- **That phase's verify:**
  `git diff --name-only HEAD~1 HEAD | grep -v -e '^tests/golden/rows/' -e '^tests/test_row_html.py$'`
  prints nothing, and
  `git diff --quiet "$(git merge-base HEAD origin/main)" -- tests/golden/rows/rights.json src/cairn/db/editing.py 'tests/golden/rows/mine*' 'tests/golden/rows/team*' 'tests/golden/rows/*-mine.*'`
  passes.
- **Later phases' verify:**
  `R=$(git log -1 --format=%H --grep='^\[feature\] Rewrite row goldens') && git diff --quiet "$R" HEAD -- tests/golden tests/test_row_html.py && env -u CAIRN_GOLDEN uv run pytest -q -p no:cacheprovider tests/test_row_html.py tests/test_row_rights.py`.
  It is stronger than rights-before-render's `git diff --quiet HEAD` (its TECH:37), which sees
  only uncommitted edits. `normalise`, `MARKS` and the golden-count test live in the diffed file.

## 3. The smoke step

**Today.**

- Steps are `Smoke.stepN()` methods returning a PASS reason; the first failure skips the rest
  (smoke.py:1352-1385). Ports are 8791-8793 and desktop is 1440×960 (:52-53).
- Step 10 is the model: it seeds its own data directory through `cairn.db` (not the UI), serves
  it with `step10.serve(data, port)` (healthz poll, step10.py:139-161), and captures its `ok`
  lines (smoke.py:733-751). list-sort's step 14 copies it.
- `step10.phone()` is 393 px with touch and fixes `viewport` (step10.py:43, :163-173), so 375 px
  needs its own factory (or list-sort's).
- Dark is `color_scheme="dark"` (step10.py:504), which works because the CSS follows
  `prefers-color-scheme` (cairn.css:29-32).
- Sideways scroll is checked by `no_sideways` (step10.py:178-182), view-only marks at
  step10.py:476-488, and `--shots` goes through `shoot()` (smoke.py:253-258).
- No step measures 44 px targets yet.

**Draft step: `tests/browser/subtasks.py`**

**Seed (db):**

- People: `ada` (editor) and `cy` (view-only).
- A public project with two sections, a text and a select column, and a grouping and due sort
  in the store.
- A parent with three subtasks (one with values) and a sub-subtask.
- A 6-level chain for the caps.
- Plain rows, with and without subtasks.

**Checklist:**

1. Desktop 1280×900, light, as `ada`: chevrons are `aria-expanded="false"` and there are no
   `.task-kids` rows. `button.tick` has the same x on rows with and without a chevron.
2. Click the parent's chevron: `aria-expanded="true"` and three rows with `fv-row` cells. Then
   expand the second level.
3. `j` repeatedly, then `k`: the `.is-selected` ids equal the shown `.task-row`s in DOM order.
   The add row is never selected.
4. In a subtask row, edit the title (Enter, POST `/t/{id}`) and the text cell. Tick it: the
   parent's `.task-row__subs` reads `1/3` with no reload.
5. Add through "Add subtask…": a new row appears and the count reads `1/4`. The section's add row
   still adds a top-level row.
6. `reload()`: the same rows are expanded and the edits survive. A second `ada` context sees the
   rows expanded too.
7. No `pageerror`s.
8. As `cy` (desktop): rows start collapsed, and expanding works. Inside `.task-kids`: zero
   `input.task-row__title`, `button.tick`, `.grip` and add-subtask row, and at least one
   `.tick--still` and `.task-row__title--text`.
9. Open the 6-level chain at 1280: the indent (the tick's x minus the top row's) grows to L4, and
   L5 equals L4. Run `no_sideways`.
10. Phone 375×812, touch, chain open: the chevron box is ≥ 44×44, the per-level indent is smaller
    than at desktop, and L3 equals L2. Run `no_sideways` with the deepest level open. Expand and
    collapse by `tap()`.
11. Repeat 8's checks at 375 as `cy`.
12. `--shots`: `subtasks-desk-light`, `subtasks-desk-dark`, `subtasks-phone-light`,
    `subtasks-phone-dark` (full page; sectioned, grouped, sorted, one task expanded), plus
    `subtasks-phone-viewonly-light`. These are the PR `question`'s evidence. Dark contexts are
    for the shots only.

In the same commit, wire the step into `smoke.py`'s list and docstring, and update `AGENTS.md`
§ Commands (steps and ports, AGENTS.md:27, :33).

## 4. Timing

**pytest on this tree** (origin/main era):

| Measure | Result |
|---|---|
| Wall time (`UV_PYTHON=3.14 uv run pytest -q -p no:cacheprovider --durations=15`) | 44.9 s |
| pytest's own figure | 224 passed in 41.5 s |
| Per test | median 0.17 s, p90 0.33 s |
| Per module | test_editing 0.27, test_fields 0.25, test_teams 0.25, test_projects 0.18 |

The slowest tests:

| Test | Seconds |
|---|---|
| `test_account_limit_keys…` | 0.87 |
| `test_spike_steps_2_3_5_and_6` | 0.60 |
| `test_every_write_route_asks_can_edit` | 0.50 |
| `test_spike_step_11` | 0.48 |
| `test_trashing_a_task…` | 0.42 |
| `test_sign_in_is_rate_limited` | 0.42 |
| several setups | 0.31–0.39 |

**Matrix tests**, rights-before-render's two modules, run in a throwaway lab:

- 80 tests in 12.4 s.
- Median 0.12 s per test; setup median 0.07 s.
- Each `Case` costs about 0.24 s in total (0.12 s for its golden, 0.12 s for R2).

**Estimate for this cycle:**

- About 35 items × 0.12–0.2 s, 7 `Case`s × 0.24 s, and the R9 counts: **+5–9 s**.
- The tree it lands on should run about 55–60 s: 41.5 s today, +5 s rights-before-render, +4 s
  team-field, +5 s list-sort, plus section-groups' share. That makes about 62–68 s after this
  cycle.

**Smoke** (not run): one more `cairn serve` (about 1 s), a db seed, about 6 contexts and about 12
page loads: **+15–25 s** locally. The base is about 56.5 s for 13 steps (team-field's PLAN), and
list-sort adds 10–15 s. CI's smoke `timeout-minutes: 15` (.github/workflows/ci.yml:32) is ample.
