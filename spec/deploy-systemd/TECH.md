---
slug: deploy-systemd
title: 'Run Cairn without a container: an example systemd unit'
kind: docs
appetite: small
status: blocked
branch: feature/deploy-systemd
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: The example unit, its section in the deploy guide, and the test that runs it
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
  attempts: 2
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -rs && test -f deploy/cairn.service && grep -q '^## Without a container$' docs/deploy.md && ! git grep -nIP '\.(com|net|org|edu|gov|io)\b' -- deploy | grep -v 'example\.org' && ! git grep -nIP '\b[RPQ][0-9]+\b' -- tests/test_deploy_unit.py
review:
  last_reviewed_commit: ffb62b0da796dd572387a71e6285c8ff10972026
  verdict: changes-requested
  blocked_reason: 'Review 1: two LOW doc lines in docs/deploy.md (F1 cairn() in POSIX sh, F2 install recipe); spot fix proposed'
  cycle: 1
---

# TECH.md — Run Cairn without a container: an example systemd unit

The **context engine and finite-state machine** for building this cycle. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/deploy-systemd/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean path).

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

## Phase P1 — The example unit, its section in the deploy guide, and the test that runs it
**Satisfies:** R1, R2, R3, R4, R5 · **Depends on:** —
**Goal:** a site can copy `deploy/cairn.service`, read what it assumes in `docs/deploy.md`, and
follow the shared sections unchanged; the suite fails if the unit stops matching `cairn serve`.

- [x] Write `tests/test_deploy_unit.py` first (PLAN § 2, "The test"), and show it red on the base
      (no `deploy/cairn.service`), with the log under `.local/deploy-systemd/`.
- [x] Write `deploy/cairn.service` (PLAN § 2, "The unit"): every line commented, the lines a site
      changes marked `site:`, no continuation lines.
- [x] `docs/deploy.md`: the intro naming both setups; `## Without a container` after section 1
      (what the unit assumes, start and check, the `cairn()` function, the container-only steps
      translated); section 2's container-only sentences; one sentence in "What CI checks".
- [x] `AGENTS.md` → What this is, and `README.md`'s deploy paragraph: name the example unit.
- [x] See the start test fail once by mutation (an `ExecStart` argument `cairn serve` doesn't
      take), confirm the mutation landed, revert, confirm `cmp`.
- [x] Deferral ledger: walk this phase's body and commit for "defer", "later", "follow-up",
      "known limitation", "not fixed here"; each needs an `issues/` file and a `ROADMAP.md` entry.
- **Verify:** the frozen `verify:` above. It reads the index (`git grep`): stage the new files by
  path first (code-build Step 6). What it checks: ruff and the full pytest run with the skip
  report (the `systemd-analyze` test is skipped on macOS and runs on CI's *Lint and tests* job);
  `deploy/cairn.service` exists; the guide has the literal heading `## Without a container`; no
  domain outside `example.org` in `deploy/`; no spec ids in the new test.
- **Human checks (no gate sees them):** the unit's comments and the new section read clearly to
  someone who runs systemd services but has never seen Cairn; `systemd-analyze verify` passes on
  CI at publish (PLAN § 5); the `cairn()` function works under a real `sudo`.
- **Touches:** `deploy/cairn.service`, `docs/deploy.md`, `tests/test_deploy_unit.py`,
  `AGENTS.md`, `README.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[docs]` commit; stop and report.
