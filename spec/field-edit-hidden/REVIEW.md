# REVIEW — An unreachable field answers like a missing one

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 6aae1c6  ·  **Base:** main (fe476d5)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 3 of ≤3 (cycle 2 at ddbb502 and cycle 1 at cdc69c8, below)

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

## Review cycle 3 (scoped): 6aae1c6

Scoped to N1's remediation: the walk widened and its comments rewritten. The evidence is in the
worktree's gitignored `.local/review3/`.

- **Gate:** green. ruff passes; pytest runs 4,310 tests with no failures in 95.4 s; the smoke passes
  all 13 steps. `tests/test_field_reach.py` takes 15.6–16.0 s, up from about 12 s, from the third
  htmx way.
- **N1 is closed:** each comment and docstring was read against the code. Cycle 2's four planted
  routes now fail the walk's comparison, and its two controls stay red. Three new routes, one per
  widened axis (a POST's own query key, a branch on the current page, a handler-set header), fail
  it too. A route keyed on an input the "doesn't try" list names passes, so the list is honest.
- **No regression:** every earlier mutant is still killed but the one judged equivalent in cycle 1.
- **A real server,** four invented people: 3,501 answers, none differing from a missing id's.

### [LOW/CONFIRMED] N3-1: one comment says the walk sends no `Accept` header; it never does

- **Where:** `tests/test_field_reach.py`, the comment on `FORMS` and `ACCEPTS`.
- **Failure scenario:** a route that answered differently only to a request with no `Accept` header
  would pass the walk, though the comment says the walk tries that way. Nothing on this branch does.
- **Routing:** make the comment say what is sent. Sending no `Accept` is further hardening, seeded.
- **Resolution:** the foreman made it exact, and tightened `_form_keys`' docstring to the literal
  `hx-vals` keys it reads (a review note, not a finding).

### Maintainer ruling (2026-12-02)

Ship with the foreman's comment fix (8d88a4d), after a rebase onto main and the full gate, without
another check. The verdict is approved on that ruling.
