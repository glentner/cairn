---
slug: safari-drag-scrolls-back
title: Keep a list's sideways scroll while a row is dragged, in Safari as in Chromium
kind: fix
appetite: small
status: in_review
branch: safari-drag-scrolls-back
base: main
current_phase: done
last_updated: '2026-12-04'
phases:
- id: P1
  name: Hold a list's sideways scroll while one of its items is dragged
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: sh spec/safari-drag-scrolls-back/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest && PYTHONPATH=. uv run python -P spec/safari-drag-scrolls-back/verify/drag_scroll.py --expect fixed && uv run python -m tests.browser.smoke && uv run python -m tests.browser.smoke --engine webkit
review:
  verdict: approved
  cycle: 3
  last_reviewed_commit: 193d1c3
  blocked_reason: ''
---

# TECH.md — Keep a list's sideways scroll while a row is dragged, in Safari as in Chromium

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/safari-drag-scrolls-back/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean path); the prototype's diff is
  [`research/prototype.patch`](research/prototype.patch).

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
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
  No earlier cycle's last phase carried a project-level obligation this cycle inherits.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the docs it
  names change **in the same commit**.

---

## Phase P1 — Hold a list's sideways scroll while one of its items is dragged
**Satisfies:** R1–R6 · **Depends on:** —
**Goal:** while a list's row or section is dragged, the view keeps its sideways scroll in
Chromium and WebKit, scrolls up and down, and doesn't move vertically as the drag starts or
ends; a board's drag still scrolls it sideways; the smoke's WebKit mark is gone and steps 18
and 24 show all of it.

- [x] Tests first, as PLAN § 2.2 says: `engine.py` (`DIFFER` loses `"drag-scrolled"`),
      `columns.py` (`drag-scrolled` a plain assertion; `drag_edges` and `drag_down`, checks
      `drag-edges` and `drag-down`; the docstring), `board.py` (`drag-sideways` after
      `archived-column`), `grouping.py` (`hold`). Then, on the base's `cairn.css`, run step 18
      and step 24 alone in each engine on ports 8866 and 8867, and the gate with
      `--expect base`, saving the logs under `.local/safari-drag-scrolls-back/red/`: step 18
      red in Chromium at `drag-edges` and in WebKit at `drag-scrolled`; step 24 green in both;
      the gate's verdicts as expected.
- [x] `cairn.css` as PLAN § 2.1 says: the rule after "While dragging (SortableJS's
      classes)", with its comment. Nothing else in the file. (Three lines in the first build;
      one since review cycle 1.)
- [x] `docs/architecture.md`: the drag paragraph's two sentences (same commit).
- [x] Fail-once: `verify/mutants.py` on the built tree: each mutant it lists killed (first
      build: `chosen`, `both-axes`, `board-too`, `no-room`, `no-delay`; since review cycle 1:
      `chosen`, `both-axes`, `board-too`, `phantom-room`, `no-rule`), the stylesheet restored
      and compared byte for byte.
- [x] Deferral ledger: walk this phase's body, the PLAN and the commit bodies after the plan
      for deferral words ("defer", "later", "follow-up", "not fixed here", "known
      limitation"); each names an `issues/` seed with a `ROADMAP.md` entry, or there are none.
- **Amendments (build):**
  - `origin/main` hadn't moved since the plan (`4649a84`); nothing merged.
  - Red on the base is the prototype's run of the same tests on the same base (logs in
    `.local/safari-drag-scrolls-back/red/`): step 18 red in Chromium at `drag-edges` ("held at
    the side, the list scrolled from 881 to 160") and in WebKit at `drag-scrolled` ("from 881 px
    to 771 px"); step 24 green in both; the gate `--expect base` as expected.
  - The first gate run went red in WebKit's smoke, step 18 `drag-down`: held at the bottom, the
    list scrolled down (0 → 369), but held at the top within the same drag it didn't come back.
    Measured apart (8 drags each, `.local/safari-drag-scrolls-back/up/`): in WebKit SortableJS's
    autoscroll often doesn't turn round within one drag, on the base's stylesheet as on this
    one (base: back up 230, 30, 260, 341, 0, 0, 341 of 341 px, and 200 of 200). So `drag_down` lifts twice:
    held at the bottom, then lifted again and held at the top; 8 of 8 drags came back fully,
    and step 18 alone passed three times in WebKit and once in Chromium. The PLAN's single drag
    is the only change; attempt recorded, the gate rerun from its first step.
  - The ledger walk found no deferral words in this phase, the PLAN, or the commit bodies after
    the plan ("later" in PLAN § 5 is about timing, not deferred work).
- **Remediation R1 (review cycle 1: F1, D1, O1; the foreman's ruling in `REVIEW.md`):**
  - [x] Red first: the review's probe (copied to `.local/safari-drag-scrolls-back/r1/` for this
        cycle's ports), `--tests jump-end --only built`, on the first build: the list snaps back
        after the drop in both engines.
  - [x] `cairn.css`: the two `.view::after` rules and their 0.2 s delay removed; the comment
        says only what the one rule does.
  - [x] GOAL: a dated note under the no-jump Clarification, as the ruling words it.
  - [x] `verify/drag_scroll.py`'s `no-jump` follows the note: overlay bars, nothing moves at
        the top or bottom, and a row held at the bottom edge and let go there leaves the view
        where the drag left it; bars that take room, the top holds and the bottom moves by no
        more than the bar's height. `verify/mutants.py`: `phantom-room` and `no-rule` replace
        `no-room` and `no-delay`. Red on the first build's stylesheet.
  - [x] Step 18's `press-holds` (O1); mutant `chosen` (M3) turns step 18 red.
  - [x] PLAN amended (banner, § 1, § 2.1, § 2.2, fit, deviations, § 4, § 5);
        `docs/architecture.md`'s drag paragraph names the cost (same commit).
  - [x] The gate, run from its first step; the probe again: no snap in either engine.
  - Evidence (`.local/safari-drag-scrolls-back/r1/`): on the first build the probe's
    `jump-end` snaps back 24 px with overlay bars and 9 px with bars that take room, in both
    engines; after, 0 in both modes and engines. The amended gate on the first build's
    stylesheet: `no-jump` WRONG (overlay end, held 1169, final 1145). Step 18 under `chosen`:
    red at `press-holds` ("from auto to {'hidden', 'auto'}"). The gate from its first step:
    pytest 5545 tests, 0 failures, 285 s; the drag gate ok in both engines; the smoke 26 of 26
    in Chromium and in WebKit, alone under the lock. `verify/mutants.py`: all five killed, the
    stylesheet restored and compared.
  - `origin/main` hadn't moved (`4649a84`); nothing merged.
- **Remediation R2 (review cycle 2: N1; the foreman's ruling in `REVIEW.md`), tests only:**
  - [x] Step 24's `drag-sideways` lifts twice, once per direction, as `drag_down` does: held at
        the board's right edge, let go there (the card lands in that column), then lifted again
        and held at its left edge and let go over its own column. It asserts the board scrolled
        right by more than 100, stood there before the second lift, came back by more than 100,
        and every column holds the cards it did; `hold` asserts each drag started.
  - [x] Step 24 alone in WebKit ten times in a row and once in Chromium; a mutant hiding the
        board's sideways scroll during a drag fails it in both engines.
  - [x] The gate, run from its first step.
  - Evidence (`.local/safari-drag-scrolls-back/r2/`): step 24 alone in WebKit 10 of 10 and in
    Chromium 1 of 1, each `drag-sideways` 333 px out and back. The mutant
    `.board:has(.is-ghost) { overflow-x: hidden; }` fails it in both engines,
    `AssertionError: (333, 0, 0, 0)`; the stylesheet restored and compared. The gate from its
    first step: pytest 5547 tests, 0 failures, 278 s; the drag gate ok in both engines; the smoke
    26 of 26 in Chromium and in WebKit, alone under the lock. No product code changed.
- **Verify:** the frontmatter's `verify:` (the spec-id scan, lint, the suite, the drag gate in
  both engines, then the smoke in Chromium and in WebKit, each run alone under the shared smoke
  lock).
- **Touches:** `src/cairn/web/static/css/cairn.css`, `tests/browser/engine.py`,
  `tests/browser/columns.py`, `tests/browser/board.py`, `tests/browser/grouping.py`,
  `docs/architecture.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[fix]` commit; stop and report.
