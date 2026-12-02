---
slug: project-dialog-spacing
title: The project dialog's labels sit clear of their controls
kind: fix
appetite: small
status: in_review
branch: fix/project-dialog-spacing
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: The visibility label above its pill, and Colour's gap from the stack
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -I spec/project-dialog-spacing/verify/dialog_layout.py && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 1428c3a3228c5643868efedf4f7bae9769037865
  verdict: changes-requested
  blocked_reason: 'F1 LOW: visibility pill took the component''s 3px padding (non-goal: pill unchanged); needs a ruling'
  cycle: 1
---

# TECH.md — The project dialog's labels sit clear of their controls

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/project-dialog-spacing/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Evidence:** [`research/prototype.patch`](research/prototype.patch), the prototype's diff
  against the GOAL commit, on which `verify/dialog_layout.py` printed all ok. No research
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

## Phase P1 — The visibility label above its pill, and Colour's gap from the stack
**Satisfies:** R1, R2, R3, R4 · **Depends on:** —
**Goal:** in the new-project and settings dialog, "Who can see it" sits above the switch's pill
and "Colour" has the dialog's field gap above it, in both themes and both widths; Settings'
theme switch renders as on the base.

- [x] Run `verify/dialog_layout.py` on the unchanged tree first and keep its log under
      `.local/`: every `label` and `colour` case is red for PLAN § 2's reasons (the legend's top
      equals the pill's top, the pill is the fieldset; the gap above Colour is 0 against 12), and
      every `theme` case is ok.
- [x] `src/cairn/web/templates/projects/form.html`: the visibility fieldset becomes
      `fieldset.field` with its legend, then a `div.segmented` holding the two radio labels
      unchanged (PLAN § 2, change 1).
- [x] `src/cairn/web/static/css/cairn.css`: `.dialog fieldset` resets `margin-inline` only, with
      a one-line comment saying the gap above comes from the form; delete `.segmented legend`
      (PLAN § 2, change 2). Leave `.theme-switch`, `.swatches` and `account/theme_form.html` as
      they are.
- [x] No spec ids in the lines added under `src/` (`AGENTS.md` § Conventions).
- [x] Docs: none change (PLAN § 3). Goldens: none change; if `tests/test_row_html.py` goes red,
      stop, since the change has reached rendering it shouldn't.
- [x] Deferral ledger (last phase): walk this phase's body and the build commit body for "do not
      fix here", "known limitation", "left as a follow-up" and like phrases, and confirm each has
      an `issues/{slug}.md` seed and a `ROADMAP.md` entry. None is expected.
- [ ] **Human check (no gate sees it), open for the maintainer:** look at the dark-theme desktop
      and phone pictures from `dialog_layout.py --shots DIR` (or a dev server's new-project
      dialog): each label sits above its control with the same gap as the others.
- **Verify:** `uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -I spec/project-dialog-spacing/verify/dialog_layout.py && uv run python -m tests.browser.smoke`.
  `dialog_layout.py` serves on 127.0.0.1:8911 and finds its base as
  `${GATE_BASE:-$(git merge-base HEAD origin/main)}`. The smoke binds shared fixed ports: run it
  under the foreman's shared lock where sibling cycles run.
- **Touches:** `src/cairn/web/templates/projects/form.html`, `src/cairn/web/static/css/cairn.css`.

### R1 — remediation of review cycle 1 (2026-12-02)

P1 reopened (`in_progress`, top status `in_progress`) from `blocked`, and its `satisfies` widened
to R4. Two foreman's rulings at review, recorded in `GOAL.md` § Clarifications the same day:

- **F1 (LOW), ruling (b).** The visibility pill follows the `.segmented` component's own padding
  (3 px), matching the Settings theme switch; `main`'s zero padding was a cascade accident. The
  non-goal *Restyling the switch* is reworded so it no longer promises the pill's old size. No
  code change for F1.
- **The team form's same defect, fixed now by the same construction.** Review's seeded
  observation: Admin → Teams' "Colour" sits 0 px under the Name/Description row because
  `.team-form fieldset { margin: 0 }` (0,1,1) outranks `.stack > * + *` (0,1,0). R4 is added to
  the GOAL for it, and the non-goal *Other forms and dialogs* narrowed to match. No seed is
  filed: the observation is fixed in this cycle, not carried.

Class sweep (Step 2.3): the defining property is "a fieldset rule that resets the block margin,
so the form's stack gap can't reach the fieldset". `cairn.css` holds two fieldset margin resets,
`.dialog fieldset` (fixed in P1) and `.team-form fieldset`; no other stylesheet in
`src/cairn/web/static/` has a fieldset rule. The theme form's fieldset sits in no `.stack` and
keeps its look (R3's gate).

- [x] `src/cairn/web/static/css/cairn.css`: `.team-form fieldset` resets `margin-inline` only,
      with a one-line comment, as `.dialog fieldset` does. `margin-inline` stays because the
      browser's own fieldset margin is inline (2 px), so deleting the reset would move the
      swatches.
- [x] `verify/dialog_layout.py` gains a `team` check (both themes, desktop and phone): on Admin →
      Teams, the gap from the Name/Description row down to the new-team form's "Colour" equals
      the gap between Name and Description (12 px; horizontal at desktop, vertical once the row
      wraps on a phone) and is more than zero. Seen red on the pre-fix stylesheet first: all four
      `team` cases `above Colour 0.0px, fields 12.0px`, every other check ok.
- [x] Before/after measured with a throwaway probe and screenshots (worktree `.local/`): gap
      above Colour 0.0 → 12.0 px in light and dark, desktop and phone; the gap below Colour
      (16 px, to the actions) and the swatches' inline margin (0 px) unchanged. A team card's
      edit form, the same include under the same rule, measures 12.0 px above Colour too; its
      right-aligned Cancel/Save row keeps its template's own `margin-top: 0`, as on `main`.
- **Gate run for R1:** ruff check and format check, `uv run pytest`, the spec gate (port 8911),
  then the browser smoke once under the foreman's shared lock, on the same tree.
