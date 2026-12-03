# GOAL — Every key a task's fields are read by writes back to that field

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** field-ids-shared-names
- **kind:** fix
- **appetite:** small · *one naming of a task's fields, made in one place, that every read shows
  and every write takes; plus one line of the MCP's tool list.*

## Problem

A task's reads (`GET /api/v1/tasks/{id}`, a project's list, My Tasks, and the MCP's `get_task`,
`list_tasks`, `my_tasks`) key its custom fields by name, in `fields: {name: value}` and
`field_ids: {name: id}`. Since `mcp-field-tools`, writes (`PATCH /api/v1/tasks/{id}`, the MCP's
`update_task`) take those same keys, and the docs tell a client to use a name "exactly as
`field_ids` shows it". The read and the write each decide what a key means, separately
(`cairn.web.api.shape.field_map`; `cairn.web.api.write._field_for`, `_named`, `_key_of`), and
they disagree.

**Reproduced on `main` @ bf6a7e8**, through both surfaces, by
`.local/field-ids-shared-names/probe.py` (not committed; its docstring gives the run line). Ada's
task is in Alpha, whose list shows a text field "Note" (A), and Beta, whose list shows a text
field named "1" (D, named with A's id), one named "Note #2" (C), and a second "Note" (B, id 2).
Each read was asked, and each key its `field_ids` showed was written back, one at a time:
**32 of 40 writes failed**, the same on the API and the MCP.

| What the read shows | Reads | Write of that key |
|---|---|---|
| `"Note": A` (the first of two fields named Note) | task, My Tasks, Alpha's list, Beta's list (as `"Note": B`) | refused: more than one field is named "Note" |
| `"1": D` (a field whose name is another field's id) | task, My Tasks, Beta's list | **writes A**, silently |
| `"Note #2": C` (a field named like another's `Name #<id>`) | Beta's list | **writes B**, silently |
| C left out of `field_ids` and `fields` (B's `"Note #2"` overwrote its key) | task, My Tasks | C can't be read or written by name |
| `"Note #2": B` | task, My Tasks | ok |

Three things cause it, each seen in the table:

- **The first of two same-named fields gets the bare name**, which writes then refuse as
  ambiguous (the seed's case). Which field is "first" depends on the order of the task's homes
  and columns.
- **A project's list keys fields among that project's columns only**, so a name unique in that
  list (`"Note"` in Alpha's list) is shared on the task, and the write refuses it; and a literal
  name in one list can mean another field on the task.
- **The read doesn't know the write's precedence**: digits that are one of the task's fields' ids
  name that field first, so a field named with those digits is shown by a key that writes
  another field. The docs state this as an exception ("reach that one by its id").

**Related, the same family at the client's eye, a different place.** `create_field` takes an
option's `colour` as `null` on both surfaces (the probe: API 201, MCP ok), and the API's
`NewOption` types it `str | None`, but the MCP's tool list offers only the twelve colour names
(`cairn.web.mcp.Option`, `Colour`). It is not the same mechanism (no field naming is involved),
but it is the same defect seen from a client: what the server says it takes differs from what
it takes. It is one schema line, the seed carries it, and this cycle closes it (R6). A bounded
read of `create_field`'s other arguments found no other mismatch.

**Where it came from.** `field_map`'s first-bare keying landed pre-factory in 54eafeb (the
`/api/v1` introduction), when `field_ids` was only a lookup: writes took ids alone. On
fe476d5's parent the probe's name writes are all refused as "Expected `int`"
(`.local/field-ids-shared-names/parent-fe476d5^.txt`). The disagreement shipped in fe476d5,
`mcp-field-tools` (#7), whose R1 made `field_ids`' names write keys and whose `_field_for` refuses
the bare name the read shows; the `colour` schema came with it. The seed was deferred from that
cycle's reviews (2026-12-01).

## Outcome / vision

A client reads a task and writes back the keys it read, and they mean the same field, always.
The rule a client sees fits in a sentence: *a field is keyed by its name; when its name doesn't
pick it out alone on that task, by `Name #<id>`.* It is decided in one place that every read and
the write both use, so the next read that shows a task's fields can't drift from the write. A
field keeps one key on a task wherever it is read, whatever order its homes and columns are in.
The tool list tells a model exactly what each argument takes.

## Acceptance criteria (the contract)

"A read" is any answer that shows a task's `fields` and `field_ids`: `GET /api/v1/tasks/{id}`,
`GET /api/v1/projects/{id}/tasks` for any of the task's homes, `GET /api/v1/my-tasks`, the task a
task write answers with, and the MCP's `get_task`, `list_tasks`, `my_tasks` and `update_task`.
"The task's fields" are the columns of every home of the task the caller can see, as
`get_task` shows them today. "A write" is `PATCH /api/v1/tasks/{id}` or `update_task` with
`fields`.

- **R1** — WHEN more than one of the task's fields has the same name, every read SHALL key each
  of them as `Name #<id>` in both `fields` and `field_ids`, and SHALL NOT show the bare name.
  A field in a project the caller can't see SHALL change none of the keys that caller is shown.
  (Q1)
- **R2** — Every read SHALL key a given field of a task by the same key for the same caller; a
  project's list still shows only that project's columns, each keyed as `get_task` keys it.
  (Q2)
- **R3** — WHEN a client writes, on either surface, any key a read of that task showed it in
  `field_ids`, the write SHALL change exactly the field that key maps to, and no other. Every
  field a read shows SHALL appear in its `field_ids` once, with its value under the same key in
  `fields`. This holds for every field name, including names that are digits and names written
  like another field's `Name #<id>`. (Q3)
- **R4** — IF a write gives a bare name that more than one of the task's fields have, THEN it
  SHALL be refused and change nothing, as today, and each key the refusal names SHALL be the key
  `field_ids` shows for that field.
- **R5** — A field's id, a name only one of the task's fields has (where no read shows that text
  as another field's key), and `Name #<id>` for a field of that name and id SHALL keep writing
  the field they write on `main` today.
- **R6** — The MCP's tool list SHALL describe `create_field`'s option `colour` as one of the
  twelve colours or `null`, and `create_field` SHALL keep taking each of them on both surfaces.
- **R7** — `docs/api.md`, `docs/mcp.md` and the MCP's tool descriptions SHALL state the one rule
  (R1–R3) where they state today's, and SHALL drop every exception R3 removes.

## Non-goals (no-gos)

- Stopping two fields from sharing a name, or from being named like an id or a `Name #<id>`:
  the web allows both today and still will.
- The web's pages: the pane and the list show names as they do; only the API and the MCP key
  fields.
- What a project's list shows: still that project's columns, only their keys follow R2.
- A compatibility alias for the old bare key of the first same-named field: R1 drops it.
- Matching names ignoring case or spaces; keys stay exact, as today.
- An audit of every MCP tool's schema against its route's body, beyond `create_field`'s option
  colour (a seed if one turns up).
- A timing bound on list reads. R2 makes a list row's keys depend on the task's other homes; the
  plan reads them for the whole page at once, not row by row.

## Clarifications

- **Q1 (resolved 2026-12-03, foreman's ruling: A):** How are fields that share a name keyed? —
  **A:** All of them `Name #<id>`, none bare (R1). Order-free: a field's key doesn't change when
  another home or column is added before it. Clients that read the first field's bare key today
  get `Name #<id>` instead; the docs say so in one sentence. Rejected: (B) keep the first bare
  and let the write take it (order-dependent, guesses); (C) every field `Name #<id>` (breaks
  every client of unique names).
- **Q2 (resolved 2026-12-03, foreman's ruling: A):** Does a project's list key its rows' fields
  as the task does? — **A:** Yes (R2). A list row keys each column it shows by the key `get_task`
  shows for it. The list read learns each row's other visible homes' field names in one batched
  query per page, never one per row; the build reports that cost. Rejected: (B) list-relative
  keys documented as read-only.
- **Q3 (resolved 2026-12-03, foreman's ruling: A):** Do names that are digits, or written like
  another field's `Name #<id>`, come under R3? — **A:** Yes, by the same function. A field whose
  bare name would reach another field is keyed so that it writes back to itself, and no field
  drops out of `field_ids`. The docs' "reach that one by its id" exception goes. Rejected: (B)
  shared names only, with a seed for the rest.
- **Q4 (foreman's ruling, 2026-12-03, at review cycle 1's remediation):** When a key a read
  shows is also a literal name two other fields share (Venue, shared, keyed `Venue #1`, beside
  two fields literally named "Venue #1"), which wins? — **A:** The shown key: R3 over R4. R1
  forces that key, so no keying avoids the overlap, and a client that read `field_ids` meant the
  field it was shown for. The precedence is: an integer id, then a key a read shows, then a
  literal name (a shared one refused, R4), then `Name #<id>`. The docs say "a key a read shows
  always writes the field it was shown for; past that, a literal name beats a parsed `#<id>`."
- **Construction (foreman's ruling, 2026-12-03, binding):** One function builds a task's key map
  (its visible fields → keys). Every read shows keys from it, and the write resolves a string key
  by that same map, so a key a read shows can only ever write the field it was shown for. An
  integer id stays a separate, explicit path. `Name #<id>` for a field whose name is unique keeps
  writing (R5), resolved by the id plus a check that the name is that field's, never by guessing.
  If the write needs more than that map plus the id path, the build stops and asks.

## Related materials

- Seed: [`issues/field-ids-shared-names.md`](../../issues/field-ids-shared-names.md)
- Probe and its runs (worktree-local, not committed): `.local/field-ids-shared-names/probe.py`,
  `base-bf6a7e8.txt`, `parent-fe476d5^.txt`.
- Source: `src/cairn/web/api/shape.py` (`field_map`, `task`, `task_list`),
  `src/cairn/web/api/write.py` (`_field_for`, `_named`, `_key_of`, module docstring),
  `src/cairn/db/fields.py` (`of_task`, `columns`), `src/cairn/web/mcp.py` (`Option`, `Colour`,
  `create_field`, tool descriptions), `src/cairn/web/api/schemas.py` (`NewOption`, `TaskChanges`).
- **Earlier contracts this one changes.** `spec/mcp-field-tools/GOAL.md` stays as its record;
  this GOAL **supersedes** its context line "a second field with the same name is keyed
  `Name #<id>`" with R1 (every field of a shared name, the first included); its R1 ("a name
  exactly as the task's `field_ids` shows it") is what R3 makes true. `docs/api.md` → Writing and
  `docs/mcp.md` state the digits exception and that a project's list is not a source of write
  keys; R7 rewrites both, per Q2 and Q3. `tests/test_field_tools.py`'s
  `test_a_name_two_fields_share_is_refused` (asserts a list shows the bare `"Note"`) and
  `test_every_field_ids_key_reaches_its_field` (accepts the dropped lookalike field) pin today's
  keys and change with R1 and R3.
