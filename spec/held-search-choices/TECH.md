---
slug: held-search-choices
title: A redraw keeps a typed search's choices, not only its text
kind: fix
appetite: small
status: in_review
branch: fix/held-search-choices
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: A control in use keeps what it shows and asks again
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.redraw --port 9082 && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
- id: P2
  name: A redraw closes only the dialog its change came from
  status: done
  satisfies:
  - R6
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
review:
  last_reviewed_commit: 1ad1a86
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — A redraw keeps a typed search's choices, not only its text

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/held-search-choices/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Drafted red tests and the prototype:** [`research/`](research/).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (§ 8, § 9,
  § Conventions; PLAN § 3).
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code
  and the `TECH.md` state change. The branch commit subject is code-build's
  (`$KB/skill/code-build.md` → Step 6), not restated here; branch commits are squashed away at
  `code-publish` per the profile's `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan`
  Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A user-visible change updates its docs page **in the same commit** (§ Conventions): here
  `docs/architecture.md`'s paragraph on the merge.
- Gates: the last step of each `verify:` reads the cycle's added lines under `src/` and `tests/`
  for spec ids; stage by path per code-build Step 6. Step 19 runs on this cycle's port 9082, never
  the smoke's 8791–8802; the smoke itself runs alone under the shared lock.

---

## Phase P1 — A control in use keeps what it shows and asks again
**Satisfies:** R1, R2, R3, R4, R5 · **Depends on:** —
**Goal:** a typed "Blocked by" search keeps its text and its choices through a redraw, asked
again and never blank; a pick still clears both; an open picker keeps working, now by the same
rule.

- [x] Apply `research/red-tests-p1.patch` (`tests/browser/redraw.py`: the Picnic seed with its
      Gear multi select, `quiet`, `held_search` at both widths, `picker_kept` on the desk). Run
      step 19 on the base and show `desk-search` red for "the choices (… then []), blank for a
      moment, not asked for again" (the plan's run: `.local/held-search-choices/red-base.log`).
- [x] `cairn.js`, per PLAN § 2: `inUse`, `loadsInto`, `askAgain`, `asking`; `put` collects the
      controls in use, merges, empties `asking`, and asks again in a microtask;
      `beforeNodeMorphed` returns `false` for a node in `asking`, and the
      `.pop[hx-get]:popover-open` clause is deleted. The comment above `held` says the rule in
      a sentence or two. `research/prototype.patch` is the plan's working copy of both.
- [x] `docs/architecture.md`: the merge paragraph names an open picker's or a typed search's
      choices, kept and asked for again once the answer is handled.
- [x] Mutants against step 19 alone (the plan's sweep, `.local/held-search-choices/mutants.log`,
      re-run on the built tree): `sync-ask`, `ask-only-in-use`, `no-skip`, `no-ask`,
      `picker-out`, `search-out` each red; record the red line of each.
- **Build (2026-12-03):** red on the base as stated (`.local/held-search-choices/build/p1-red-on-base.log`);
      the source is the plan's prototype, unchanged. Mutants on the built tree, all red
      (`build/mutants-p1.out`): `sync-ask` and `ask-only-in-use` on the pick check (the old
      choices under the cleared field), `no-skip` on "blank for a moment", `no-ask` on "not
      asked for again", `picker-out` on "blank for a moment, its choices (3 then 0), the choice
      taken", `search-out` on all three of the search's. Gate log: `build/p1-gate.log`.
- **Verify:** the frontmatter `verify:` (ruff, step 19 on port 9082, the spec-id scan).
- **Touches:** `src/cairn/web/static/js/cairn.js`, `docs/architecture.md`,
  `tests/browser/redraw.py`.

## Phase P2 — A redraw closes only the dialog its change came from
**Satisfies:** R6 · **Depends on:** P1
**Goal:** the add-field dialog stays open, with what was typed, through a redraw answering a
change sent from outside it; the field added from it still closes it. The full gate is green.

- [x] Merge `origin/main` first (signed) if it has moved, the Safari smoke cycle included.
- [x] Apply `research/red-tests-p2.patch` (`dialog_kept` on the desk); show `desk-dialog` red on
      the P1 tree for "the dialog open False" (the plan's run:
      `.local/held-search-choices/proto-p1.log`).
- [x] `cairn.js`: `land(xhr, html, from)` closes `#dialog` only when it contains `from`;
      `htmx:beforeSwap` passes `event.detail.elt`, `stillHere` passes `event.target`; the
      comment above `land` says so.
- [x] `docs/architecture.md`: the same paragraph says a redraw closes the dialog only when its
      change came from it.
- [x] Mutants `dialog-always` and `dialog-never` red against step 19 alone.
- [x] Look, in a throwaway at 1440 and 375 px: a typed search across a redraw, and a pick (the
      old choices linger one round trip, PLAN § 3). Write what was seen in this body.
- [x] Deferral ledger: walk P1 and P2's bodies and commit messages for deferral phrases; each
      has an `issues/` seed and ROADMAP entry, or there are none.
- **Build (2026-12-03):** `origin/main` had moved (#36, #37), merged signed before the phase;
      `redraw.py` and `cairn.js` came through untouched, the Safari cycle had not landed. Red on
      the P1 tree as stated (`.local/held-search-choices/build/p2-red-on-p1.log`); the source is
      the plan's prototype, byte for byte. Mutants `dialog-always` ("the dialog open False") and
      `dialog-never` (the dialog never closes on its own field added) red
      (`build/mutants-p2.log`).
- **Looked (2026-12-03, `build/look.py`, screenshots beside it):** at 1440 and 375 px the typed
      search, its text and its one choice show after the pane's Done redraws the page, as before
      it. After a pick the field clears and the old choices go 12 to 16 ms later on a local
      server, too short to see.
- **Ledger (build, 2026-12-03):** no deferral phrase in either phase's body or in the branch's
      commit messages; no seed filed.
- **Verify:** the frontmatter `verify:` (the profile's full verify, the smoke alone under the
  shared lock), with the spec-id scan.
- **Touches:** `src/cairn/web/static/js/cairn.js`, `docs/architecture.md`,
  `tests/browser/redraw.py`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note
   the amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[fix]` commit; stop and report.
