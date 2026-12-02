# REVIEW — Sort the list, and remember each person's view

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) and the repo's `AGENTS.md` § Invariants
> **only**. It does not see `PLAN.md` or `TECH.md`. Every finding cites an **executed** command, not
> an assertion.

- **Reviewed commit:** c8446ed  ·  **Base:** main (3ee2c38)  ·  **Date:** 2026-12-02
- **Verdict:** approved (cycle 4, a scoped quick check, by the maintainer's choice)
- **Cycle:** 4. Cycle 1 was at a43a9c6, below. Mirrors `review.cycle` in `TECH.md`.

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- `uv run ruff check . && uv run ruff format --check . && uv run pytest` exits 0 (431 tests).
- The browser smoke, run by the builder on this HEAD, passed all 14 steps.
- **A live probe, `probe_e2e.py`, through `bin/throwaway.sh`:** 186 PASS, 0 FAIL.
  - origin/main's code built a schema-6 database with tied and reordered rows.
  - The branch upgraded it. It took the `pre-v7` backup and changed no stored row, and every page,
    API and MCP order was identical before and after.
  - Expected orders came from the reviewer's own implementation of R2–R5 over raw SQL. Every key
    in both directions matched, on the API and the MCP alike.
  - It ran as an editor, a view-only viewer, a second editor, and outsiders to a private project.
- **A mutation sweep:** 67 mutants, 61 killed, 3 equivalent, 3 unpinned (F3, F4). Every mutant
  was restored.

## Requirement → evidence matrix

| R-ID | Verified how | Status |
|------|--------------|--------|
| R1 | 7 keys and field columns in both directions; probe per key | ✅ |
| R2 | Oracle match on every key and type, API and MCP | ✅ |
| R3 | Probe: undated rows last both ways | ✅ |
| R4 | Probe: section order, loose tasks first | ✅ · page ties unpinned (F4) |
| R5 | Grips and drag under manual | ✅ |
| R6 | No grip and no drag on every redraw path; sections still drag | ✅ |
| R7 | One arrow, reversal, view-only buttons, editor's column menu kept | ✅ |
| R8 | Control beside the pill for every viewer | ❌ partial (F2) |
| R9 | No activity row; the sort follows the person; others unchanged | ✅ · Reset's reach unpinned (F3) |
| R10 | Reset only with an own sort, then follows the default | ✅ |
| R11 | 403 naming the rule; one activity row; others follow | ✅ |
| R12 | Upgrade on old-code data: every order unchanged | ✅ |
| R13 | API = MCP = oracle; identical refusal sentence; docs | ✅ |
| R14 | Hidden equals missing on the web, API and MCP | ✅ |

**Invariants:** § 1, § 2, § 3 (additive; STRICT; `pre-v7` backup), § 7, § 8 and § 9 (goldens in
their own commit, header markup only) hold. No operating-manual drift.

## Findings

### [HIGH/CONFIRMED] F1: spec R-ids in test code

- **Where:** `tests/test_list_view.py:160, 189, 321, 374, 410, 438, 472, 544`. The section headers
  run `# R5: …` to `# R14: …`.
- **Touches:** § Conventions ("No spec R#/P# ids in source code"). `main`'s tests carry none.
- **Routing (the class):** no R, P or Q id anywhere in `src/` or `tests/`. Describe each section by
  its behaviour. Add the reviewer's `git grep` as a check to the gate.

### [MEDIUM/CONFIRMED] F2: no direction choice while the list is manual (R8)

- **Where:** `src/cairn/web/templates/components/view_control.html:27`. The direction items show
  only while a sort is on.
- **Failure scenario:** going from manual to "due date, descending" takes two picks. R8 says the
  chooser offers every sort in R1 "and both directions", unconditionally.
- **Routing:** the foreman's ruling. While the list is manual, each key in the chooser offers both
  directions (for example, a key row with ↑ and ↓ targets of at least 44 px under a coarse pointer).
  While a sort is on, the chooser keeps today's direction items. Pin it on the page, and add it to
  the smoke's phone check.

### [LOW/CONFIRMED] F3: Reset's reach is unpinned (R9, R10)

- **Where:** `src/cairn/db/views.py:85`. Mutant S5 (Reset deletes everyone's sort on the project)
  and mutant S6 (Reset deletes the person's sort on every project) survive. The probe catches
  both.
- **Routing:** pin that Reset drops only that person's sort on that project. Check another
  person's sort and the same person's sort on another project.

### [LOW/CONFIRMED] F4: ties and empty values on the list page are unpinned (Q2, R3, R4)

- **Where:** `src/cairn/web/routes/projects.py:74`. Mutant T3 (rows pre-sorted by reverse id when
  a sort is on) survives. Ties are tested only through `/api/v1`.
- **Routing:** pin page order with two tied and two empty rows in one section, and in the loose
  block, in both directions, against the manual order.

## Human-gate triggers

None. No finding cites a high-blast-radius path. The migration and `mcp.py` carry no finding.

## Review cycle 2 — changes-requested (2026-12-01)

- **Reviewed commit:** 7066d17 · **Mode:** a fresh blind pass over the full spec-excluded diff,
  with the R8 ruling given as contract.
- **Cycle 1's F1–F4 are closed.** No spec ids remain. Each key offers both directions under the
  manual order. Reset reaches only that person's sort on that project. Page ties keep the manual
  order.
- **Verification:**
  - `pytest` exits 0 (433 tests).
  - `drive.py` passes 105 of 105 checks against a GOAL-written oracle. It covers 56 sorts on four
    surfaces (redraw, reload, API, MCP), an upgrade of a v6 database served by main's code, and five
    people across three projects.
  - Mutation sweep: 61 mutants, 55 killed, 1 equivalent, 4 survivors (F3, F4).

### [MEDIUM/CONFIRMED] F5: a long number-field name in the head takes clicks meant for other heads (R7)

- **Where:** `src/cairn/web/templates/projects/list.html:70-74` (the new sort-button heads), with
  `cairn.css:1098` (`.list__col--number { justify-self: end; }`) and `cairn.css:1124-1125`.
- **Failure scenario:** a right-aligned number head grows to its name's width and overlaps the
  earlier heads. A click at the centre of "Due date" posts `field:3:asc`. That happens from 21
  characters for an editor and 25 for a view-only person. Names may be up to 60. The overlap
  exists on main, but there it only hid text; this change turns it into a wrong sort.
- **Routing (the class):** every sortable head takes clicks only within its own column's track, at
  every width and for every viewer and name length up to the limit. A head's label truncates
  inside its track. Pin it in the smoke with a 60-character field name of each alignment, by
  clicking each head at its centre with a real mouse and asserting the sort it posts.

### [MEDIUM/CONFIRMED] F6: with a long field name, the chooser's ↑/↓ buttons sit outside the menu (R8, ruling)

- **Where:** `cairn.css:1228` (`.picker { display: grid }`, an auto track), `cairn.css:1264-1265`
  (`.picker__row`) and `cairn.css:1213-1215` (`.pop` at a 280 px max width with `overflow-y: auto`).
- **Failure scenario:** a row's label never wraps or truncates, so its buttons spill 34–124 px
  past the menu's edge. That starts at 28 characters on the phone and at 40 on desktop. Smoke
  step 14's `thumb_sized` checks only size, and `tap()` scrolls into view, so that gate is hollow.
- **Routing (the class):** every chooser row keeps both direction buttons fully inside the visible
  menu, at every width, for names up to the limit. The label truncates, never the buttons. Pin it
  with a hit test: `elementFromPoint` at each button's centre returns that button, with no scroll.
  Run it at 1440, 393 and 375 px, with a 60-character field name.

### [LOW/CONFIRMED] F7: the `start`, `completed` and `created` sorts are unpinned (R2)

- **Where:** the `ranked` fixture (`tests/test_list_sort.py:89-137`) ranks every key the same way.
- **Failure scenario:** these mutants survive:
  - `o-start-due`: sorts by due date instead of start;
  - `o-completed-created`: sorts by creation time instead of completion;
  - `o-created-id`: sorts by id instead of creation time.
- **Routing (the class):** a fixture in which every key ranks the tasks differently, so that a sort
  by the wrong key fails for every key in R1. It needs two tasks created in the same second (ties),
  and a task made first but finished last.

### [LOW/CONFIRMED] F8: "403 before the sort is checked" on make-default is unpinned (R11)

- **Where:** `src/cairn/web/routes/views.py:93-95`. Mutant `rv-default-parse-first` survives.
- **Routing:** pin that a non-editor posting a bad, a missing or a valid sort gets the same 403
  naming the rule, with nothing changed.

### Scope notes (no routing)

- Make-default also drops the editor's own sort. That is a recorded deviation in the plan.
- `?sort=a&sort=b` uses the last value.

## Human-gate triggers (cycle 2)

None. F5 and F6 cite a template and CSS. F7 and F8 cite tests and a route that isn't on the list.

## Review cycle 3 — changes-requested (2026-12-01)

- **Reviewed commit:** 50f027b · **Mode:** scoped to F5–F8's remediation, by a fresh reviewer,
  under the maintainer's instruction to pace for session limits.
- **F5–F8 are closed.**
  - F7 and F8: the four mutants are killed against the full suite (434 tests).
  - F5: real clicks and taps at 1440, 1024 and 800 px for both viewers post their own column's sort
    (11 of 11), and a pixel sweep finds no cross-column points.
  - F6: 30 of 30 arrows sit inside the menu, and the menu never scrolls sideways.
  - The smoke's new checks go red when the old CSS is planted.
- **Gate:** green, with the 14-step smoke passing.

### [MEDIUM/CONFIRMED] N1: pickers near the window's right edge now hug the edge and creep on scroll

- **Where:** `src/cairn/web/static/css/cairn.css:1233` (`.picker { grid-template-columns:
  minmax(0, 1fr) }`) with `src/cairn/web/static/js/cairn.js:200-227` (`place()` and its scroll
  listener).
- **Failure scenario:** a single-select or person picker opened from the list's last column, with
  options wider than about 208 px. It opens 216 px wide with no gap to the edge. Each scroll event
  moves it 8 px left and widens it. On base it was 262 px wide with an 8 px gap.
- **Cause:** the menu's minimum content width is now 0, so its width follows the space left of
  its current `left`.
- **Routing (the class):** every picker keeps its intrinsic width and its 8 px edge gap wherever
  it opens. Repeated `place()` calls are idempotent: the same position and width on every scroll.
  Labels still truncate within the menu's max width. The fix must not reopen F6. Pin it in the
  smoke: open a select and a person picker from the last column at 1440 and 1024 px, assert the
  gap and width, scroll several times, and assert nothing moved.

### [LOW/CONFIRMED] N2: the 44 px touch width on sort heads is unpinned for short names

- **Where:** `cairn.css:2071` (`.list__sort { min-width: 44px }`). Removing it passes the
  smoke and the suite, yet a tap on a one-letter number head ("I") then posts the next column's
  sort.
- **Routing:** extend step 14's head checks to short names (1–4 characters, of each alignment)
  with touch, at 1440, 1024 and 800 px.

### [Cosmetic] N3: under touch, a short number name sits at the start of its 44 px button

- **Where:** `cairn.css:2071`.
- **Routing:** keep a number head's name at its column's end under touch too.

## Human gate (cycle 3)

Cycle 3 is the last before escalation. The foreman is running one more remediation round now so
the fix is ready. Shipping after it needs the maintainer's ruling in the morning: a scoped
verification, or a fourth review.

## Review cycle 4 — approved (2026-12-02)

This was a scoped quick check of `50f027b..c8446ed` (CSS plus smoke step 14). The maintainer chose
it over a fourth full review once three cycles had been used. The evidence is in `.local/review4/`.

- **N1:** gone at HEAD. Next to the right edge, the person picker holds 1152–1432 (280 px) and the
  select picker 1170–1432, both 8 px from the edge. Neither moves after three scrolls, at 1440 or
  1024 px. On the `50f027b` CSS, the picker creeps to 1216, 1208 and then 1200.
- **N2:** pinned. Removing the 44 px touch minimum turns `short-heads` red, and only the new check
  sees it.
- **N3:** gone. A short number name sits 0.0 px from its button's end, where it sat 24.2 and 7.2 px
  short before.
- **Each new check is red on its own old rule only.** Run in isolation, the other checks stay green.
- **F5 and F6 still hold:** 11 of 11 column heads post their own sort in every configuration. The
  chooser keeps every arrow in its menu (30 of 30), ends long labels in an ellipsis (8 of 8) and
  doesn't scroll sideways.
- **The gate:** ruff passes; pytest passes 434 of 434; the smoke passes all 14 steps (step 14 runs
  33 checks).
- **New findings:** none. The touch overlap of "Add a field", already on main, is unchanged. It is
  seeded separately.
