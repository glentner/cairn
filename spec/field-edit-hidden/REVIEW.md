# REVIEW — An unreachable field answers like a missing one

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** cdc69c8  ·  **Base:** main (fe476d5)  ·  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **Gate:** green, 966 tests counting subtests. On base, the new tests fail 167.
- **Live probe:**
  - Covers 3501 answers, with an admin, an editor, a non-editor and the private project's owner.
  - Runs every `/f/` and `/o/` variant, direct and htmx, against out-of-reach fields of all seven
    types and against a missing id.
  - On HEAD there are 0 problems. On base, 1190 leaks and 67 changed states.
- **Reachable fields:** byte-identical to base (1236 answers).
- **API and MCP:** answer like a missing id, with no change.
- **Mutants:** 51 in all. Seven decision mutants and eight planted routes survive. They are the
  findings below.

## Requirement → evidence

| R-ID | Status |
|------|--------|
| R1–R6 | ✅, live |
| R7 | partly met: the walk misses F1–F4 |

## Findings

### [MEDIUM/CONFIRMED] F1: restoring an archived option of an unreachable field is untested

- **Where:** `tests/test_field_reach.py:81`. `reach` holds no archived option.
- **Failure scenario:** mutant D13 checks reach only for live options. It survives the full
  suite, and under it an admin restores an archived option of another person's private field
  (200, and the database changes).
- **Routing (the class):** every option state, live and archived, is out of reach alike. Add an
  archived option to the unreachable fixtures. Restore it, rename it and move it. Show D13 red.

### [LOW/CONFIRMED] F2: unreachable fields cover only three types

- **Where:** `tests/test_field_reach.py:80`. Mutant D15 survives.
- **Routing:** every field type the library has is out of reach alike. Draw the fixture from
  `fields.TYPES`, and fail when a new type has no case.

### [LOW/CONFIRMED] F3: the walk compares only some headers

- **Where:** `tests/test_field_reach.py:91` (`TELLING`).
- **Routing:** compare every response header except per-request values such as Date, using an
  allow-list of headers that are expected to vary.

### [LOW/CONFIRMED] F4: the walk's comment overclaims

- **Where:** `tests/test_field_reach.py:219-221`.
- **Routing:** either have the walk vary `Accept` and the form keys it sends, or say plainly what
  it doesn't try. Prefer the first if it's cheap.

## Human-gate triggers

None: tests only.
