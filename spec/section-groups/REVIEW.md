# REVIEW — Groups inside sections, as collapsible swim lanes

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) and the repo's `AGENTS.md` § Invariants
> **only**. It does not see `PLAN.md` or `TECH.md`. Every finding cites an **executed** command, not
> an assertion.

- **Reviewed commit:** e83f2ef  ·  **Base:** `feature/list-sort` (7066d17), stacked  ·  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3. Mirrors `review.cycle` in `TECH.md`.

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- `uv run ruff check . && uv run ruff format --check . && uv run pytest` exits 0 (473 tests).
- The browser smoke, run by the builder on this HEAD, passed all 15 steps.
- `probe_http.py`, driving `cairn serve` through `bin/throwaway.sh`: 198 of 198 PASS. The cast was
  an editor, view-only people, an outsider to a private project, a disabled person, duplicate team
  names and a lower-case name.
- `probe_look.py` in Chromium checked the approved lane look point by point, for an editor and a
  reader at 1440 and 375 px. All points pass.
- A mutation sweep: 60 Python and template mutants plus 2 JS mutants. Every one was restored.
  Survivors: v05 (F1); t03 (equivalent); s09 (a coverage note). The JS mutants j01 and j02 are
  killed by smoke step 15.

## Requirement → evidence matrix

| R-ID | Verified how | Status |
|------|--------------|--------|
| R1 | Every task lands once, in its section; loose tasks are grouped; no empty lane | ✅ |
| R2 | The choices are exactly None, Owning team, Assignee, and the single-select and person columns | ✅ |
| R3 | Pill, avatar and "No value" headers; the count equals the rows, even while folded | ✅ |
| R4 | Option order (with archived), names ignoring case, "No value" last; rows follow the sort | ✅ |
| R5 | Folds kept per person and per section, through a fresh client and a reload; Reset keeps them | ✅ · ❌ unpinned on section delete (F1) |
| R6 | 37 lane adds; history; no add row for archived or disabled values; refusals leave nothing | ✅ |
| R7 | Drag within a lane, or into the same value's lane elsewhere; cross-value drops refused | ✅ |
| R8 | Control label; Reset; default by editors only | ✅ |
| R9 | A stale own grouping falls back to the default; a stale default renders ungrouped | ✅ |
| R10 | API order = page order = contract; `group` member; MCP = API | ✅ |
| R11 | Eight bad groups get the same sentence; no private id leaks | ✅ |
| R12 | View-only: headers, counts and folds; no add rows, no grips | ✅ |
| R13 | 44 px toggle at 375 px; one line; truncation; no sideways scroll | ✅ |
| R14 | Grouped asks ≤ ungrouped; mutants p03 and s10 killed | ✅ (s09 a coverage note) |
| Ruling: lane look | Measured on every point for both viewers | ✅ |
| Ruling: team deferral | `issues/group-by-team-field.md` and its ROADMAP entry | ✅ |

**Invariants:** § 2, § 7, § 9 and § Conventions hold.

## Findings

### [MEDIUM/CONFIRMED] F1: deleting a section can drop another section's folds, and no test sees it

- **Where:** `src/cairn/db/views.py:196` (`"prefix": f"{section_id}/"` in `forget_section`);
  `tests/test_group_folds.py:197` deletes section 9 with 19 kept, ids that don't share a prefix.
- **Failure scenario:** mutant v05 drops the `/`. With 12 sections, a fold in section 10 is
  forgotten when section 1 is deleted (`probe_v05.py`: PASS at HEAD, FAIL under the mutant).
- **Routing (the class):** deleting a section forgets only that section's folds. Pin it where a
  deleted section's id is a digit prefix of another folded section's id (1 with 10–19 folded), and
  likewise for lane folds. Show v05 red.

### Coverage notes (not findings)

- **t03 (equivalent):** the lane add's `Action.TASK` check is implied by PROJECT on the task's only
  home. There is no test of the TASK refusal; add one if it's cheap.
- **s09:** a template ask keyed by a lane's value id survives, because the fixture's value ids fall
  inside the settled task ids. Widen the R14 fixture so value ids fall outside them, if it's cheap.

## Human-gate triggers

None. F1 cites `src/cairn/db/views.py` and a test, and neither is on the high-blast-radius list.

## Review cycle 2 — approved (2026-12-01)

- **Reviewed commit:** 7941ae5 · **Mode:** scoped to F1's remediation, run by the original reviewer,
  under the maintainer's instruction to pace for session limits. `src/` is identical to e83f2ef.
- **F1 is closed.** v05, t03 and s09 are each killed by the full suite (475 tests), each in exactly
  its new test. `probe_v05.py` passes at HEAD. The new tests' expectations come from the contract,
  and each guards against passing vacuously.
- **Gate:** ruff check, ruff format and pytest exit 0 (475 tests). No new issue.

## Review cycle 3 — changes-requested (2026-12-02)

- **Reviewed commit:** 4b869ad, the same content as de02ed5.
- **Mode:** a scoped check of the team-column integration round, after the restack onto list-sort
  and then onto main (`e2b054b`).
- **Evidence:** `.local/review3/`.

**Verified:**
- R1–R6 and R8–R14 hold for team columns against a real server. The probe passed 121 of 121
  checks, with an editor and a view-only person, at 1440 and 375 px. API and MCP agree.
- 21 of 23 mutants are killed. tl8 is equivalent.
- After the restack, the layout grouped and ungrouped is identical (column heads, row cells and
  the view menu).
- The gate passes: 806 tests. The smoke passes all 15 steps.

### [MEDIUM/CONFIRMED] F1: team lanes' order by name is unpinned

- **Where:** `src/cairn/db/grouping.py:140-143` (`_team_lane`). The fixtures are at
  `tests/test_list_groups.py:90-94` and `tests/test_group_view.py:53-54`.
- **Failure scenario:**
  - Mutant tl2 orders team lanes by id, and it survives all 806 tests. Both fixtures create
    their teams in name order, so id order equals name order.
  - Teams created out of order (Beta, Ops, alpha, Ops) then come out Beta, Ops, alpha, Ops, both
    for the team column and the owning team, on the page and in the API.
- **Routing (the class):** every lane that orders by name is pinned against id order.
  - Create the fixtures' teams out of name order and show tl2 red with the existing
    `named_lanes` test.
  - Check each other name-ordered lane kind (person, owning team) for the same coincidence.

**Coverage note (LOW, not routed):** the branch's R14 test never groups by a team or person
column. The reviewer's stand-alone `test_r14_team.py` covers it and passes.

**Outside this diff (main's team-field code):** a team cell's pill is clipped without an ellipsis
at desktop and phone widths. This is seeded separately.

**Ship decision:** this was cycle 3. The maintainer chose a fix plus a quick scoped check
(2026-12-02).

## Review cycle 4 — changes-requested, one LOW, pinned by the foreman (2026-12-02)

A scoped quick check of cycle 3's F1, chosen by the maintainer after cycle 3.

- **Reviewed commit:** 3bc982c · **Base:** main (e2b054b) · evidence in `.local/review4/`.
- **Gate:** ruff passes; pytest runs 806 tests with no failures; the smoke passes all 15 steps
  (step 15 runs 17 grouping checks).
- **F1 of cycle 3 is closed:** tl2 is red on the API test and on the page test. Each named kind
  (owning team, team column, assignee, person column) has a red order mutant for each of id
  order, first appearance, case and "No value" first, killed by an order assertion, not a crash.
  Cycle 3's 21 killed mutants are all still killed; tl8 still survives, as judged then.

### [LOW/CONFIRMED] F1: on the page, person lanes by id can't be told from by name

- **Where:** `tests/test_group_view.py`, the board fixture. It makes Bo, Cy and Eve in name
  order, so the page's new order assertion separates id order from name order for the team kinds
  only.
- **Failure scenario:** mutant pgPI re-sorts only the page's person lanes by id after the shared
  splitter, and passes all 806 tests. A project whose people weren't made in name order would draw
  its assignee and person-column lanes out of name order. The API's order is pinned (asI, pcI red).
- **Routing:** pin a person made last and named first on the page.
- **Resolution:** the foreman kept the check's probe as a test (e9accae): Abe is made last and
  holds a Program task's assignee and Lead, and both person groupings draw his lane first, by
  name, in the API's order. pgPI is red against it: `E AssertionError: ('assignee', ['Bo Example',
  'Eve Example', 'Abe Example', None])`, 213 tests.

### Noted, not routed

- pgPC (the page alone sorts person lanes by raw name, case-sensitive) changes nothing on the
  board's names. Case is pinned through the API for every kind.

### Maintainer ruling (2026-12-02)

Ship with the foreman's pin (e9accae), without another check. The verdict below is approved on
that ruling.
