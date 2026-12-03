---
slug: pane-rights-before-render
title: Settle the pane's editing rights before rendering
kind: refactor
appetite: small
status: in_review
branch: refactor/pane-rights-before-render
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Every handler settles what its templates draw
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R5
  - R6
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/pane-rights-before-render/verify/gate.sh p1
- id: P2
  name: The globals read settled answers only; the docs say so
  status: done
  satisfies:
  - R4
  - R7
  - R9
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: sh spec/pane-rights-before-render/verify/gate.sh p2
- id: R1
  name: 'Review 1: settle asks each question once; blockers on their own keyword; R3 pinned'
  status: done
  satisfies:
  - R3
  - R4
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/pane-rights-before-render/verify/gate.sh p2
review:
  last_reviewed_commit: 51bb9d0e70ffa92007607acf2918a510a424a7b4
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Settle the pane's editing rights before rendering

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/{slug}/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean plan).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.

---

## Phase P1 — Every handler settles what its templates draw
**Satisfies:** R1, R2, R3, R5, R6, R8 · **Depends on:** —
**Goal:** every page and fragment that draws an edit control has its answers settled by its
handler; no rights or blocker statement runs while a template renders. The globals keep their
fallback until P2.

- [x] Tests first (red on the base, evidence under `.local/pane-rights-before-render/`):
  `tests/test_row_rights.py` loses `PANE`, `ROW` and `is_the_panes`; gains `SURFACES` with
  `test_every_surface_reads_answers_settled_before_rendering`, and
  `test_a_pane_spends_the_same_statements_for_2_subtasks_and_20` (PLAN § 2 → Tests).
- [x] `http.settle(request, *, task=(), **asked)`: one keyword per action, `task` settling
  blockers too; the loop and the `target in allowed` write unchanged. Rename the five callers'
  keywords (`task=`, `project=[…]`, `field=`).
- [x] Settle at each site of PLAN § 2's table: `pane_context` (now takes `request`), `_comments`,
  `_comment`, `_notes`, `_people`, `attachments._section`, `attachments.view`, `fields.pick`,
  `projects._form`.
- [x] Mutants (see each fail, revert by copy): the pane's settle dropped (killed by 11
  tests and the probe gate's `no-rights-in-render`, `no-blockers-in-render`, `subtasks-flat`);
  a wrong answer settled, `trash` answered by the `assign` rule (killed by
  `pane-two-homes.ivy` and `.uma`, and by the probe gate's `html`), in place of PLAN's
  settle-all-True, which `test_only_the_rule_decides_who_may_edit` rejects on its shape alone.
- **Amendment (build, 2026-12-03):** the trash-as-assign mutant (settle answering `trash`
  with the `assign` rule) survived the drafted tests, since every `SURFACES` task had one
  home; the probe gate's `html` caught it (`pane.pat`). Two cases join `SURFACES`,
  `pane-two-homes.{ivy,uma}` (a task in two projects, each viewer editing one), which kill it.
  `SURFACES` is 33 requests, not PLAN's 31.
- **Verify:** `sh spec/pane-rights-before-render/verify/gate.sh p1`: ruff, the full suite,
  then `verify/pane_gate.py`, whose `ok` labels are `base-source`, `head-source`,
  `base-asks`, `status`, `no-rights-in-render`, `no-blockers-in-render`, `rights-no-more`,
  `subtasks-flat`, `html`.
- **Touches:** `src/cairn/web/http.py`, `src/cairn/web/routes/{tasks,attachments,fields,projects,mine,teams,people,views}.py`,
  `tests/test_row_rights.py`.

## Phase P2 — The globals read settled answers only; the docs say so
**Satisfies:** R4, R7, R9 · **Depends on:** P1
**Goal:** `can_edit` and `blockers` read the request's answers and raise `http.Unsettled` on
one nobody settled; § Invariants 2 and the docstrings say every template reads settled
answers.

- [x] Test first: `test_an_answer_nobody_settled_fails_and_reads_nothing` (red on P1: the
  global reaches for a database).
- [x] `can_edit` and `blockers` become lookups; `Unsettled(LookupError)` names the global, the
  target, the action and `http.settle`; `ANSWERS` names the scope key.
- [x] Docs: `AGENTS.md` § Invariants 2 (every template reads answers its handler settled; an
  unsettled one fails the render; the "other templates ask … as they render" sentence goes);
  `cairn.db.editing` module docstring, last paragraph (docstring only); the test docstrings
  in `tests/test_editing.py::watching` that describe templates asking.
- [x] Mutant: the strict global answering False on a miss instead of raising (see it fail).
- [x] Deferral ledger: walk P1 and P2 for deferral phrases ("left as", "follow-up", "known
  limitation", "not fixed here"); each needs an `issues/` seed and a ROADMAP entry. None are
  expected.
- **Amendment (build, 2026-12-03):** the strict-global-answers-False mutant is killed by
  `test_an_answer_nobody_settled_fails_and_reads_nothing` alone; PLAN § 4's "and by the
  probe's HTML" doesn't hold, since every probed ask is settled and none misses. The ledger
  walk found no deferral phrase in P1, P2 or the branch's commit bodies, so no seed was
  filed. `docs/architecture.md` restated the rule R9 rewrites, so it changes with it, and
  `pane_context`'s settle got its subtask note as a comment line (formatting only).
  The gate's first run went red in the census plugin itself: the new unit test calls the
  globals with a stand-in request, which the plugin's handler lookup didn't expect. The plugin
  now counts only requests the app is serving (a route handler in scope); a mutant that drops
  the notes' settle shows it still records real misses. Re-run from the start, green.
- **Verify:** `sh spec/pane-rights-before-render/verify/gate.sh p2`: ruff, the full suite once
  with `verify/asks_plugin.py` on and its census checked empty (`ok census-empty`), the probe
  gate, then the browser smoke alone under the shared lock.
- **Touches:** `src/cairn/web/http.py`, `src/cairn/db/editing.py` (docstring),
  `AGENTS.md`, `docs/architecture.md`, `tests/test_row_rights.py`, `tests/test_editing.py`
  (docstring).

## Phase R1 — Review 1: settle asks each question once; blockers on their own keyword; R3 pinned
**Satisfies:** R3, R4 · **Depends on:** P2
**Goal:** REVIEW.md cycle 1, F1–F3, one class (a settle that asks for more than the request's
templates read), fixed by construction per the foreman's ruling of 2026-12-03.

- [x] Base: `origin/main` 1ebb682 merged (signed); the spec probe and the reviewer's
  `probe_surfaces.py` re-run on it. Every base number equals 53e6290's.
- [x] Gate first (F1's world): `pane_probe.py` gains `lone` (no subtasks) and `kin` (two
  subtasks Asa has expanded, so on her list), loaded in a page as Asa and Vic and redrawn as
  Asa. Red on the reviewed code merged onto 1ebb682: `rights-no-more` fails on 5 of the 6 new
  surfaces (+2 each).
- [x] `settle` is idempotent per request: a key in the request's answers is never asked again,
  a blocker count already taken never taken again, ids deduplicated. It takes the asks of a
  part drawn inside another as mappings of its keywords (`*drawn`), merged with its own, so a
  list and the pane inside it settle in one statement per question.
- [x] `pane_context` settles nothing: it returns its asks (`asks`); the pane alone settles
  them (`task_view`, `redraw`), and the four list pages settle them with their own
  (`extra.pop("asks", {})`).
- [x] `blockers=[…]` is its own keyword; `task=[…]` no longer implies it. Settled by the list
  pages, the branch fragment and the pane (its task and subtask lines); not by notes, people,
  attachments or the viewer. The `blockers` global's `Unsettled` message names
  `blockers=[...]`.
- [x] R3 pinned in the suite: `tests/test_rights_spent.py`, eight cases (the pane in a page and
  a redraw, for a task with no subtasks and one whose subtask is on the list; a subtask's
  pane; the comment editor; the person and team pickers), each held to the rights statements
  base spent on it, measured by running the same module on a 1ebb682 tree (build evidence).
  `test_a_request_asks_each_question_once` pins idempotency and the merge directly;
  `COUNTS_NOTHING` pins no blocker count on surfaces that draw none.
- [x] Mutants: the reviewer's three survivors, re-asking a settled key (rule and count), the
  pane settled apart from its list, and `task=` implying blockers again; each killed.
- [x] Docs: `AGENTS.md` § Invariants 2 and `docs/architecture.md` (one keyword per question,
  each asked once per request); `settle`'s and `blockers`' docstrings.
- **Verify:** `sh spec/pane-rights-before-render/verify/gate.sh p2`, which runs the profile's
  four steps (ruff check, ruff format, the full suite with the census plugin on, the smoke
  alone under the shared lock) and the probe gate.
- **Touches:** `src/cairn/web/http.py`,
  `src/cairn/web/routes/{tasks,projects,mine,teams,people,views}.py`, `AGENTS.md`,
  `docs/architecture.md`, `tests/test_row_rights.py`, `tests/test_rights_spent.py`,
  `spec/pane-rights-before-render/verify/pane_probe.py`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
