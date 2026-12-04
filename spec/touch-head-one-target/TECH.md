---
slug: touch-head-one-target
title: One touch target per column name in the list's head
kind: feature
appetite: small
status: in_review
branch: touch-head-one-target
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Each column's name opens its menu by touch
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  - R7
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/touch-head-one-target/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_view.py tests/test_editing.py tests/test_row_html.py && uv run python -m tests.browser.widths --port 8852 && uv run python -m tests.browser.sorting --port 8853 && uv run python -m tests.browser.columns --port 8854 && uv run pytest && uv run python -m tests.browser.smoke && uv run python -m tests.browser.smoke --engine webkit
review:
  last_reviewed_commit: 61564b7
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — One touch target per column name in the list's head

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/touch-head-one-target/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean plan, appetite small).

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
- The smoke in `verify:` runs alone, under the foreman's shared smoke lock, after the steps
  before it pass on the same tree (the build brief). Probes and single steps use ports
  8851–8860 only.

---

## Phase P1 — Each column's name opens its menu by touch
**Satisfies:** R1–R7 · **Depends on:** —
**Goal:** by touch, every named column's head cell is one target, its name, which opens the
column's menu (sorts, and an editor's field actions); with a mouse the head is as on `main`, and
the chevron's menu gains the sorts at its top. Step 22 measures it; steps 14 and 18 read the
name as drawn.

- [x] Red first, on the base: `tests/test_list_view.py::test_each_column_name_opens_its_menu_by_touch`
  (no touch name), `tests.browser.widths` (step 22's `touch`: no `.list__name` in the cell) and
  `tests.browser.sorting` (step 14's 1024 px touch run: no `.list__name`), logs under
  `.local/touch-head-one-target/`.
- [x] `projects/list.html`: the `names` and `column_menu` macros (PLAN § 2) replace
  `sort_button` and the inline field menu; every named column calls both; the header comment
  says the rule.
- [x] `cairn.css`: `.list__name` shares `.list__sort`'s look and is hidden outside the
  coarse-pointer block; in it the head's sort buttons and chevrons are hidden and the name fills
  the middle zone; the split's rules and the touch chevron-glyph rule are deleted.
- [x] `cairn.js` `place`: the drawn opener. Keep clear of the `DRAG` block (another cycle).
- [x] Tests: `test_editing.py`'s "column menu" means the field actions; `test_list_view.py`'s
  menu test and its editor/viewer chevron test; step 22 (`widths.py`) `touch` in place, `split`
  and its helpers gone; step 14 (`sorting.py`) and step 18 (`columns.py`) read the drawn name.
  Before rewording any user-facing text, grep `tests/` for the phrase.
- [x] Goldens: `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, in a commit of
  their own right after the phase's (AGENTS.md § Invariants, Goldens).
- [x] For a human: screenshots of the 1024 px touch head, a column's menu open, light and dark,
  under `.local/touch-head-one-target/shots/` for the PR.
- [x] Ledger: walk this phase for "do not fix here", "known limitation", "follow-up"; each has
  an `issues/` file and a `ROADMAP.md` entry, or there are none.
- **Verify:** the frontmatter `verify:` (the spec-id gate reads the index: stage first, per
  code-build's staging rule).
- **Touches:** `src/cairn/web/templates/projects/list.html`, `src/cairn/web/static/css/cairn.css`,
  `src/cairn/web/static/js/cairn.js`, `tests/test_list_view.py`, `tests/test_editing.py`,
  `tests/browser/widths.py`, `tests/browser/sorting.py`, `tests/browser/columns.py`,
  `tests/golden/rows/`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[feature]` commit; stop and report.
