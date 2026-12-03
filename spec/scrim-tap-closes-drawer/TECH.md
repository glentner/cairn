---
slug: scrim-tap-closes-drawer
title: Close the drawer on a tap on its scrim, in WebKit on touch too
kind: fix
appetite: small
status: in_review
branch: fix/scrim-tap-closes-drawer
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: The scrim is a button, and the suite holds every click hook to a control
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  verify: sh spec/scrim-tap-closes-drawer/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_click_targets.py tests/test_row_html.py && uv run python -I spec/scrim-tap-closes-drawer/verify/goldens_scrim.py && uv run python -I spec/scrim-tap-closes-drawer/verify/scrim.py --port 9253 && uv run python -m tests.browser.step10 --port 9254 && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: bf77629
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Close the drawer on a tap on its scrim, in WebKit on touch too

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/scrim-tap-closes-drawer/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Evidence:** [`research/red-tests.patch`](research/red-tests.patch), the test, red on the
  base; [`research/prototype.patch`](research/prototype.patch), the prototype's production diff,
  on which P1's targeted steps were green (the full suite and the smoke are the build's). No
  research fan-out: lean path.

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

## Phase P1 — The scrim is a button, and the suite holds every click hook to a control
**Satisfies:** R1, R2, R3, R4 · **Depends on:** —
**Goal:** a tap on the scrim closes the drawer in WebKit on touch as a click does elsewhere; the
scrim looks and reads as before; a plain element carrying a document click listener's hook
fails the suite.

- [x] Apply `research/red-tests.patch` and run it on the unchanged `src/`, keeping the logs
      under `.local/scrim-tap-closes-drawer/logs/`: `tests/test_click_targets.py` red 1 of 2
      (`<div data-close-drawer> in layouts/app.html:27`), `verify/scrim.py` red at its first
      row (a `div`), `verify/goldens_scrim.py` red (the goldens aren't rewritten yet).
- [x] `src/cairn/web/templates/layouts/app.html`: the scrim as `<button class="scrim"
      type="button" tabindex="-1" aria-hidden="true" data-close-drawer></button>` (PLAN § 2,
      change 1).
- [x] `src/cairn/web/static/css/cairn.css`, `.scrim`: the comment line and the reset line
      (`margin: 0; padding: 0; border: 0; appearance: none; -webkit-tap-highlight-color:
      transparent`) (change 2). No other rule in the file changes.
- [x] `tests/test_click_targets.py` as in the patch (change 3).
- [x] `AGENTS.md` § Invariants 8, the B18 bullet: one sentence that an element a document-level
      click listener reaches through a `data-*` hook is a `<button>` or an `<a href>`, pointing
      at `tests/test_click_targets.py` (change 4), in the phase's commit.
- [x] Goldens: `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, committed on their own
      after the phase's commit (§ Invariants 9), subject `[fix] Build scrim-tap-closes-drawer
      P1: regenerate the row goldens`. The gate runs on the tree with both.
- [x] No spec ids in `src/` or `tests/` (`verify/no-spec-ids.sh`).
- [x] Mutants (PLAN § 6), each confirmed to land and seen red, then restored with `cmp`: the
      scrim back to a `div`; a `<span data-collapse>` in a template; an `<a data-copy>` without
      `href`; the reader cut to the listener's first line; `palette.js` dropped from the scripts
      read; `border: 0` and `padding: 0` dropped; `tabindex` dropped. Harness and logs in
      `.local/scrim-tap-closes-drawer/`.
- [x] Docs: none on `main` names the scrim (PLAN § 2); `docs/iphone.md` isn't on `main` (GOAL
      Q2), so its line is the hand-back's note.
- [x] Deferral ledger (last phase): walk this phase's body and the build commits' bodies for
      "do not fix here", "known limitation", "left as a follow-up" and like phrases, and confirm
      each has an `issues/{slug}.md` seed and a `ROADMAP.md` entry. None is expected.
      Walked 2026-12-03: none found.
- [ ] **Human check (no gate sees it), open for the maintainer:** the tap on the scrim in Linux's
      WebKit (pull request #40's WebKit job, once that branch merges `main`) and on an iPhone;
      on the iPhone, no grey flash over the page on the tap.
- **Verify:** the frontmatter's `verify:`. `verify/scrim.py` serves on 127.0.0.1:9253 and
  `tests.browser.step10` on 9254, this cycle's own ports; `verify/goldens_scrim.py` finds its
  base as `${GATE_BASE:-$(git merge-base HEAD origin/main)}` and reads the working tree's
  goldens. The smoke binds shared fixed ports: run it alone, under the foreman's shared lock.
- **Touches:** `src/cairn/web/templates/layouts/app.html`, `src/cairn/web/static/css/cairn.css`,
  `tests/test_click_targets.py`, `AGENTS.md`, `tests/golden/rows/`.
