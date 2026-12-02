---
slug: field-unit-clear
title: A number field's unit can be cleared
kind: fix
appetite: small
status: in_progress
branch: fix/field-unit-clear
base: main
current_phase: P1
last_updated: '2026-12-01'
phases:
- id: P1
  name: An emptied unit replaces the stored one, logged and shown everywhere
  status: pending
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  - R7
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && sh spec/field-unit-clear/verify/no-spec-ids.sh
review:
  last_reviewed_commit: ''
  verdict: none
  blocked_reason: ''
  cycle: 0
---

# TECH.md — A number field's unit can be cleared

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/field-unit-clear/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Evidence:** [`research/prototype.patch`](research/prototype.patch), the prototype's diff
  against the GOAL commit (the fix and the test module, green on the full verify). No research
  fan-out: lean path.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work (docs, tests, isolated leaf
  modules). Any phase touching the profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3 — the circuit breaker
  runs on this file, not on session memory.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the calling
  shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`;
  REVIEW.md's "Cycle {n}" mirrors it and the ≤3-cycle bound is graded against it. `--verdict approved`
  also clears `review.blocked_reason` unless one is passed explicitly.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation (mpsearch's
  `## Times` quote, taken as `code-build` Step 4 says). A plan that drops one says why in `PLAN.md`.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.

---

## Phase P1 — An emptied unit replaces the stored one, logged and shown everywhere
**Satisfies:** R1, R2, R3, R4, R5, R6, R7, R8 · **Depends on:** —
**Goal:** emptying a number field's unit in its dialog removes it: the field stores no `unit`
key, shows bare numbers on every surface, and the library's log records the unit going to none.
Every other save behaves as on the base.

- [ ] Write `tests/test_field_unit.py` first (the prototype's copy is in
      `research/prototype.patch`) and run it on the unchanged tree: the four cases of
      `test_emptying_the_unit_shows_bare_numbers_everywhere` and
      `test_emptying_the_unit_logs_it_going_to_none` (`empty` and `spaces`) fail at their
      post-save assertion; the six pins pass. Name sections and tests by behaviour, with no spec
      ids (the gate's `no-spec-ids.sh` reads the cycle's added lines under `src/` and `tests/`
      for `\b[RPQ][0-9]+\b`).
- [ ] `src/cairn/web/routes/fields.py`, `update_field`: replace the outer merge. For a number,
      `settings = fields.clean_settings(fld.type, {**fld.settings, **data})`; for any other type,
      `settings = fld.settings`. A comment says why: a number's cleaned settings are all of its
      settings and no unit is no `unit` key, so they replace the stored ones. Keep the inner
      merge (stored, then form): it is what keeps places and unit when a save leaves them out.
      Never store `"unit": null` (PLAN § 2).
- [ ] `src/cairn/db/fields.py`, `clean_settings`: docstring only, stating that it returns a
      number's whole settings, with the unit left out when empty, which is how a number has none.
      No code change there.
- [ ] Leave the logging lines in `update_field` as they are: they already log
      `(old.settings.get("unit"), new.settings.get("unit"))` in the same transaction.
- [ ] Goldens: none change. If `tests/test_row_html.py` goes red, stop: the fix has reached
      rendering it shouldn't, and goldens are never rewritten to make this phase pass.
- [ ] Docs: none change (PLAN § 2, Docs). `docs/api.md` and `docs/mcp.md` already say a number
      with no unit lists it as null.
- [ ] Deferral ledger (last phase): walk this phase's body and the build commit bodies for
      "do not fix here", "known limitation", "left as a follow-up" and like phrases, and confirm
      each has an `issues/{slug}.md` seed and a `ROADMAP.md` entry. None is expected.
- [ ] **Human check (no gate sees it):** on a dev server, open a number field's dialog from a
      project's list, set a unit, then empty the box and tab away; close the dialog and see the
      list redraw with bare numbers, and the task pane likewise.
- **Verify:** `uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && sh spec/field-unit-clear/verify/no-spec-ids.sh`.
  Stage per code-build's staging rule (`$KB/skill/code-build.md` → Step 6) before the run: the
  spec-id scan reads the working tree against `${GATE_BASE:-$(git merge-base HEAD origin/main)}`,
  so a new file must be staged to be seen.
- **Touches:** `src/cairn/web/routes/fields.py`, `src/cairn/db/fields.py`,
  `tests/test_field_unit.py`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
