# PLAN — Every key a task's fields are read by writes back to that field

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (`kind: fix`, appetite small,
> research skipped by the foreman); the drafted red tests are
> [`research/red-tests.patch`](research/red-tests.patch).

## 1. Summary

One function, `cairn.web.api.shape.field_keys`, decides every field's key on a task from the
fields the caller can see there: its name when the name picks it out alone, else `Name #<id>`.
Every read shows its keys, a project's list included (its rows' other homes read in one batched
query), and the write resolves a string key by the same map after the id path. The write's own
key analysis (`_named`, `_key_of`) goes. Separately, the MCP's option `colour` schema offers
null. Two phases: the key map, then the schema line with the full gate.

## 2. Design

**The rule** (`shape.field_keys(shown) -> dict[int, str]`, field id → key). A field's name
*picks it out alone* among the task's fields when no other of them has that name, the name isn't
digits that `ids.read` takes as another of their ids, and it isn't another field's
`f"{name} #{id}"`. Then its key is its name; otherwise `f"{name} #{id}"`. The condition reads
only the set, never its order, so a field's key is the same wherever and in whatever order it is
read. Keys are distinct by construction: two `Name #<id>` keys differ in their id; a bare key
never equals a `Name #<id>` key (the third clause); two bare keys are two unshared names.

**Reads** (`src/cairn/web/api/shape.py`).
- `field_map(shown, values, among=None)` builds `fields` and `field_ids` from
  `field_keys(among or shown)`, keeping `shown`'s order. `task(…, among=…)` passes it through.
- `task_detail` is unchanged in shape: its `shown` is the task's visible fields, so
  `among = shown`.
- `task_list` reads every row's visible fields with one query, `fields.of_tasks(conn, me.id,
  task_ids)`. In a project's list a row shows that project's columns, keyed among its visible
  fields; on My Tasks a row shows its visible fields (which replaces today's per-row
  `of_task` loop with that one query). A project list's columns are always among the row's
  visible fields: `tasks.for_project` returns tasks homed in that project, which
  `project_or_404` has shown is visible, and both reads drop archived fields.

**Batched fields** (`src/cairn/db/fields.py`). `of_tasks(conn, user_id, task_ids, *, first=None)
-> dict[int, list[Field]]` is `of_task`'s query over `json_each(:tasks)`, ordered by task first;
`of_task` becomes `of_tasks(…, [task_id], first=first)[task_id]`. One SQL text, so the pane and
the API can't drift on visibility (§ 1: the query keeps `project_visible('p')`).

**The write** (`src/cairn/web/api/write.py`, `_field_for`). In order:
1. digits that `ids.read` takes as one of the task's fields' ids: that field (the id path, as
   today);
2. a key of `field_keys(shown)`: its field;
3. `Name #<id>` where the id is one of the task's fields and the name is that field's: that
   field (a unique name's long form, R5);
4. otherwise a refusal: when more than one of the task's fields has the key as its name, today's
   sentence, naming each one's key from the same map; else "isn't one of this task's fields".

Step 4 only words the refusal; it reaches no field. That is the map plus the id path plus the
name-checked `Name #<id>` the ruling names, and nothing else. `_named` and `_key_of` are
deleted. Because a bare key is never digits naming another field's id, steps 1 and 2 never
disagree, so ids mean what they always have.

**Tool list** (`src/cairn/web/mcp.py`). `Option.colour` is typed `str | None` with the twelve
names and null in its enum, and its description says null takes the next colour, as leaving it
out does. `create_field` already passes options through unvalidated (`Raw`), so only the schema
changes.

**Docs** (same commit as the behaviour, § Conventions). `docs/api.md` (the task shape, and
Writing), `docs/mcp.md` (`update_task`'s fields), the MCP's server instructions and the
`list_fields` / `update_task` descriptions, and `write.py`'s module docstring state the one rule
and drop "a project's list shows only that project's fields" as a reason to re-read, and "reach
that one by its id". `docs/api.md` says in one sentence that the first of two same-named fields
used to be shown by its bare name and no longer is.

### Design fit

- **Seam:** `cairn.web.api.shape`, the one place a task's JSON is decided; the write already
  imports it.
- **Adds:** one rule, "a name, unless it doesn't pick the field out alone, then `Name #<id>`",
  in one function that reads and writes share.
- **Cost:** about +45 / −45 production lines under `src/` (`field_keys` and `of_tasks` added;
  `_named`, `_key_of` and the shared-name branch of `_field_for` removed), docs apart.
- **Case analyses:** none grown. The write's four-way key analysis (id, shared name, listed key,
  unique name, `Name #<id>`) shrinks to the id path, one lookup and one name check.
- **Deleted:** `_named`, `_key_of`, `field_map`'s first-come bare key, and My Tasks' per-row
  field query.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `field_keys`' "no other field has the name" clause; keys decided among the caller's visible fields (`of_task`/`of_tasks` keep `project_visible`) |
| R2 | `task_list` keys each row among `of_tasks`' visible fields, `task_detail` among the same set |
| R3 | `field_keys`' digits and `Name #<id>` clauses (distinct keys, none another's id); the write resolves by the same map |
| R4 | `_field_for` step 4 names each field's key from `field_keys` |
| R5 | `_field_for` steps 1 and 3; unique names keep their bare key |
| R6 | `mcp.Option.colour`'s schema |
| R7 | the docs and descriptions listed above, in the phases that change the behaviour |

## 3. Invariant gate (AGENTS.md constitution check)

- **§ 1 Visibility.** Keys are decided among the fields of homes the caller can see, through
  `of_tasks`, whose SQL is `of_task`'s with `project_visible('p')`; a hidden field changes no key
  (R1 second sentence, tested for Bo on the task, a list and My Tasks). A hidden field stays
  "isn't one of this task's fields", never a 403.
- **§ 2 Editing and the activity log.** Untouched: `_field_for` still runs inside
  `change_task`'s transaction after the editing rule, and logs as before.
- **§ 7 The MCP.** Tools stay thin; only the `Option` schema and description text change. The
  high-blast-radius file is touched for text and one type, no logic.
- **§ 9 Tests.** Made-up people from the existing fixtures; no goldens change (the web's rows
  don't show keys).
- **§ Conventions.** Docs in the same commit; `ids.read` for the digits clause; no spec ids in
  `src/` or `tests/`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | — | — |

## 4. Rabbit holes (resolved)

- *Is a list's column ever outside the row's visible fields?* No (§ 2 Reads), so `field_keys`
  over the visible set covers every column shown.
- *Order dependence.* The rule reads the set only; `test_every_key_a_read_shows_writes_its_field`
  puts the lookalike before the field whose key it imitates.
- *Adversarial pass (planner, 2026-12-03).* Each mutant below passes the base suite or a weaker
  test and is killed by a drafted test: keys among a list's columns only (Beta's list would key
  its Stage bare: killed by the list-equals-task assertion); the digits clause dropped (Venue's
  id writes Venue: killed by the write-back loop and the digits test); the lookalike clause
  dropped (two fields on one key, one dropped: killed by "each field once"); keys among every
  home, not visible ones (Bo sees `Venue #<id>`: killed by the visibility test on all three
  reads); the name check in step 3 dropped (killed by `test_a_hash_key_names_its_own_field_only`);
  a unique `Name #<id>` no longer written (killed by Bo's `Venue #<id>` write). The write-back
  loop alternates two values per type so every write changes its field, and asserts exactly one
  history row for exactly that field: a write that reaches nothing can't pass.

## 5. Risks & open questions

- A client reading the first same-named field by its bare key breaks; the ruling accepts it and
  the docs say so (R1, Q1).
- My Tasks moves from one fields query per row to one per page, and a project's list gains one
  query per page. The build measures statements per list read, base against branch, and reports
  them.

## 6. Verification strategy

- **Red on base:** `research/red-tests.patch` applied to bf6a7e8 fails 9 cases, each for the
  defect (the digits key, a field missing, `Venue` bare for Ada, a list's bare `Note`, no null in
  the colour enum); `.local/field-ids-shared-names/plan/red-on-base.log`.
- **P1 gate:** ruff, `tests/test_field_tools.py`, `tests/test_api.py`, `tests/test_mcp.py`, and
  no spec ids in the cycle's added lines; the probe re-run shows 0 failed write-backs.
- **P2 gate:** the profile's full verify (the smoke under the shared lock), plus the spec-id scan.
- **No gate sees:** none; every behaviour is a JSON answer the tests read.
