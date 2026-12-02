# REVIEW — A custom field that holds a team

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** ca63cde  ·  **Base:** main (fe476d5)  ·  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **Gate:** ruff check, ruff format and pytest exit 0 (669 tests). `tests/test_team_field.py` fails
  57 of 57 on origin/main.
- **Live drive** (`drive.log`): 94 pass and 3 fail, all 3 F1. It ran on the web, `/api/v1` and the
  MCP, with an editor, a viewer, an outsider, teams named alike, and teams named "1" and "2027".
- **Migration 007**, on SQLite 3.53.1, 3.45.1 and 3.54.1 (`mig_probe.log`, `mig_oldsqlite.log`):
  - A v6 database with rows in every table upgrades with every row unchanged.
  - Only `field` and `task_value` change, plus the new index. The `pre-v7` backup is good.
  - `integrity_check` and `foreign_key_check` are clean.
  - The guard fails the migration whole when the edit misses, and a clash rolls everything back.
- **Mutation sweep:** 47 mutants, 40 killed, 1 control, 3 equivalent, 3 reachable survivors (F2,
  F3, F4).

## Requirement → evidence

| R-ID | Status |
|------|--------|
| R1–R4 | ✅ live, plus mutants killed |
| R5 | ✅, but F2 and F3 are unpinned |
| R6 | ✅ on ordinary input; ❌ F1 |
| R7–R9 | ✅ |

## Findings

### [MEDIUM/CONFIRMED] F1: a team value of more than 4300 digits answers 500

- **Where:** `src/cairn/db/fields.py:580` and `src/cairn/web/api/write.py:278`. Python's
  `int()` digit limit raises `ValueError`.
- **Failure scenario:**
  - web `POST /t/{id}/fields/{fid}` answers 500;
  - `PATCH /api/v1/tasks/{id}` answers 500;
  - MCP `update_task` returns a generic error with no key named.
  - Nothing changes.
- **Context:** person and single-select values have the same 500 on main; the team arm inherits it.
- **Routing (the class):** every id parse in the value path refuses digits that can't be an id
  before calling `int()`, with a range or length check, in per-type words naming the key. Cover
  this cycle's team arm, and fix person and select in the same helper if it's shared. Widen
  `issues/field-value-id-parse.md` to name the >4300-digit class and correct its MCP sentence (F5).
- **Gate:** `.venv/bin/python -m pytest -p no:cacheprovider .local/review1/test_probe_controls.py`

### [MEDIUM/CONFIRMED] F2: the `< 2**63` bound on digit strings is unpinned

- **Where:** `write.py:278`. Mutant M18 survives.
- **Failure scenario:** `"9223372036854775808"` would answer 500 instead of 400.
- **Routing:** add the string form to `BAD_VALUES`.

### [MEDIUM/CONFIRMED] F3: "digits are an id first" is unpinned

- **Where:** `write.py:278-280`. Mutant M49 (name first) survives.
- **Failure scenario:** a team named "1" while team 1 exists; `"1"` must mean team 1.
- **Routing:** pin it with that fixture.

### [LOW] F4: `PRAGMA writable_schema = OFF` is unpinned

- **Where:** `007_team_field.sql:20`. Mutant M41 survives.
- **Routing:** pin that the migrating connection has `writable_schema` 0 afterwards. Read the
  same connection, not a fresh one.

### [LOW/CONFIRMED] F5: the seed's prose is stale

`issues/field-value-id-parse.md:22-24`. Fold the fix into F1.

## Human-gate triggers

None. No finding is in a high-blast-radius file. F4 cites the migration, but a test pin closes it.
The migration's own behaviour passed every probe.

## Review cycle 2 — changes-requested (2026-12-01)

- **Reviewed commit:** d5d6b7f · **Mode:** scoped to the remediation of cycle 1's findings, run by
  the original reviewer under the maintainer's instruction to pace for session limits. Because
  `parse_id` reaches beyond the team type, it was driven everywhere it runs.
- **F1 is closed.** The live drive passes 97 of 97, and a 5000-digit value is refused on every
  surface with nothing changed. Every call site's old-parse mutant is killed except N1.
- **F2, F3 and F4 are closed.** Their ported mutants are killed.
- **F5 is closed** apart from N5. Every remaining site the seed lists still fails as the seed says.
- **`parse_id` everywhere** (`drive2.log`): 154 of 154 pass. Normal ids work, including leading
  zeros, the largest valid id, int, string and `{id}`. The resolution orders hold, and refusals
  keep each type's words with nothing changed.
- **Gate:** 682 tests (509 tests plus 173 subtests), exit 0. 21 mutants: 15 killed, 2
  equivalent (P5, P6), 3 unpinned (N1–N3).

### [MEDIUM/CONFIRMED] N1: the `Name #<id>` key parse is unpinned

- **Where:** `write.py:216`. Mutant C6 survives.
- **Failure scenario:** `Stage #<5000 digits>` would answer 500.
- **Routing:** pin it on `/api/v1` and the MCP.

### [MEDIUM/CONFIRMED] N2: "an option's digits are its id before any label" is unpinned

- **Where:** `write.py:255`. Mutant O1 survives.
- **Routing:** pin it with an option labelled with another option's id.

### [LOW/CONFIRMED] N3: `lstrip("0")` before the length check is unpinned

- **Where:** `fields.py:595`. Mutant P4 survives.
- **Routing:** pin that a 24-character zero-padded id is accepted on the web and the API.

### [LOW] N4: non-ASCII decimal digits are now refused as ids on every surface

The foreman accepts this behaviour change. It matches what the API already did for option digits
and field keys, and it refuses only crafted input, with nothing changed. **Routing:** say so in
`docs/api.md`, in one clause.

### [LOW/CONFIRMED] N5: two slips in the seed's text

- **Where:** `issues/field-value-id-parse.md`.
- **Routing:**
  - `clean_changes` should read `tasks.clean`;
  - add `routes/fields.py:48,71-74` (`_PANE_URL` / `int(match[1])` in `_list`, which answers 500
    on a huge `HX-Current-URL` task id).

## Human-gate triggers (cycle 2)

None.

## Review cycle 3 — approved (2026-12-01)

- **Reviewed commit:** ded2218 · **Mode:** a foreman verification scoped to N1–N5, under the
  maintainer's instruction to pace for session limits. The remediation changes no production code:
  `git diff d5d6b7f ded2218 -- src` is empty. So cycle 2's full drive of `parse_id` on every surface
  (154 of 154) still holds.
- **N1–N3 are closed.** The builder's red/green runs use the reviewer's own mutants verbatim:
  - C6: exit 1, `tests=6`, failures=2;
  - O1: exit 1, `tests=2`, failures=2;
  - P4: exit 1, `tests=1`, failures=1.

  All three are green without their mutant. The foreman re-ran `tests/test_team_field.py` and
  `tests/test_field_tools.py` on ded2218: green.
- **N4 and N5 are closed.** `docs/api.md` states the ASCII-digits rule, and the seed's text is
  corrected.
- **Gate:** the builder's run on ded2218 exited 0, with 512 tests plus 173 subtests and the smoke at
  13 of 13.
- **Human gate:** none of cycles 1–3 is on a high-blast-radius path. The maintainer signed off
  migration 007's design at the plan gate, and CI's container job runs it on the production image's
  SQLite.
