# REVIEW — Sort the list, and remember each person's view

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) and the repo's `AGENTS.md` § Invariants
> **only**. It does not see `PLAN.md` or `TECH.md`. Every finding cites an **executed** command, not
> an assertion.

- **Reviewed commit:** a43a9c6  ·  **Base:** main (3ee2c38)  ·  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3. Mirrors `review.cycle` in `TECH.md`.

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
