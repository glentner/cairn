---
slug: list-header-scrolls-off
title: Keep the project header in view when the list scrolls sideways
kind: fix
appetite: small
status: in_review
branch: fix/list-header-scrolls-off
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Pin the project's header, notice and empty state with the list's lines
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
  verify: sh spec/list-header-scrolls-off/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest && PYTHONPATH=. uv run python spec/list-header-scrolls-off/verify/each_check.py --port 9078 --expect fixed && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: b799a8b
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Keep the project header in view when the list scrolls sideways

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/list-header-scrolls-off/TECH.md`);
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

## Phase P1 — Pin the project's header, notice and empty state with the list's lines
**Satisfies:** R1–R7 · **Depends on:** —
**Goal:** from 720 px the project's header and archived notice, and the list's empty state, stay
in view at the left of a list scrolled sideways, pinned by the list's own construction; the
left end, the phone and a list that isn't wide are as on `main`; step 18 shows it at 1440 and
1024, mouse and touch.

- [x] Tests first: `tests/browser/columns.py` as PLAN § 2.2 says (the Winter Fair in `seed`,
      `SHAPES`, `header_in_view`, `at_rest`, `goes_up`, `header_pins`, `menu_beside`,
      `lines_in_view`, `page_lines` per shape, the Bake Sale's `at_rest`, the pane check in
      `heads-in-view` after the view transition, the phone's header box, the hold after the
      hover in `drag-scrolled`, the `--shots` names, the docstring). Then, with the base's
      `cairn.css` in place, run `each_check.py --expect base` and step 18 alone on ports
      9078 and 9074, saving both logs under `.local/list-header-scrolls-off/red/`: `pinned`
      and `lines-right` red at every width, `lines-left` red at 1024, the rest green; step 18
      stops at `page-lines` ("the header is out of view").
- [x] `cairn.css` as PLAN § 2.1 says: `.project { display: contents; }` and the header's and
      notice's sticky `left: calc(4px - var(--s6))`; `.empty` in the list lines' rule, whose
      `left` is written `calc(4px - var(--s6) - var(--s2))`; the empty state's gutter margin;
      the block's comment rewritten. All inside the 720 px block.
- [x] `docs/architecture.md`: the width paragraph names the header, the archived notice and the
      empty state among the pinned lines, and `display: contents` (same commit).
- [x] `tests/browser/smoke.py`: step 18's summary names 1024 among its widths (one string; the
      file is the Safari cycle's, so nothing else in it changes).
- [x] Fail-once: delete `.project { display: contents; }` (the file copied aside first), run
      `each_check.py --expect fixed`, see it red, restore with `cp` and confirm with `cmp`.
- [x] Screenshots: `.local/list-header-scrolls-off/probe.py` on the built tree into
      `.local/list-header-scrolls-off/after/`, beside the base's in `before/`, and step 18's
      `--shots` (`columns-header-1440`, `columns-header-1024`). For a person: the pinned header
      reads aligned with the section heads, 4 px inside the view's edge, light and dark.
- [x] Deferral ledger: walk this phase's body, the PLAN and the commit bodies after the plan for
      deferral words ("defer", "later", "follow-up", "not fixed here", "known limitation"); each
      names an `issues/` seed with a `ROADMAP.md` entry, or there are none.
- **Amendments (build):**
  - `origin/main` moved twice after the plan (#36, #37); merged before the build. Neither
    touches these files but `docs/architecture.md`, a paragraph away; the patch applied cleanly.
  - On the base's `cairn.css` step 18 stops earlier than the plan said: at the pane check in
    `heads-in-view` (the header's name off the view with the pane open at the right end, at
    1280), before `page-lines`. Red for the defect either way; `each_check.py --expect base`
    gives every check's verdict (`.local/list-header-scrolls-off/red/`).
  - The ledger walk found no deferral words in this phase, the PLAN, or this cycle's commit
    bodies after the plan.
- **Verify:** the frontmatter's `verify:` (the spec-id scan, lint, the suite, every check alone
  on the fix, then the full smoke, run alone under the shared smoke lock).
- **Touches:** `src/cairn/web/static/css/cairn.css`, `tests/browser/columns.py`,
  `tests/browser/smoke.py`, `docs/architecture.md`.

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
