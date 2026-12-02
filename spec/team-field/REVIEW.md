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
