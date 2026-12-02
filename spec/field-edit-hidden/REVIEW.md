# REVIEW — An unreachable field answers like a missing one

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** ddbb502  ·  **Base:** main (fe476d5)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 2 of ≤3 (cycle 1 at cdc69c8, below)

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

## Review cycle 2 (scoped): ddbb502

The evidence is in `.local/review2/`.

**Closed:** F1 to F4. D13, D15 and all eight planted routes are red, and nothing that cycle 1
killed survives. D12 and A04 are equivalent.

**Verification:**
- The live probe gave 3501 answers with 0 problems. The 1236 in-reach answers are identical to
  base.
- The gate exits 0: 3230 tests, and the smoke passes all 13 steps.
- Production code is unchanged since cycle 1.

### [LOW/CONFIRMED] N1: the walk's comments still describe more than it sends

- **Where:** `tests/test_field_reach.py:111-113` (`VARYING`), `:233-242` (the `_form_keys` docstring)
  and `:263-267` ("What the walk doesn't try").
- **Failure scenario:** the comments overstate what the walk sends.
  - **Form keys:** they say the walk sends every key a page sends. It sends the keys the templates
    name, but not the drag keys `cairn.js` posts, nor query-string keys.
  - **htmx headers:** they imply htmx's headers, but only `HX-Request` is sent.
  - **`VARYING`:** it drops `date`, which the test client never sends, so it hides only a `Date`
    header that a handler sets itself.

  Four planted routes keyed on these survive the walk. That's a deeper layer of a class already
  pinned, which R7 doesn't name.
- **Routing:** the same class as F4. Make the three comments say exactly what the walk sends, and
  drop `VARYING` or say what it would hide. Widening the walk is optional. Whatever stays
  unwidened is seeded as further hardening.
