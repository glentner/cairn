# 02 — Setting values by field name and option label (R1, R2, Q6)

## 1. Today's path

`PATCH /api/v1/tasks/{id}` → `write.update_task` → `live_task_or_404` → `write.change_task`,
whose one `db.write()` does the plain edits, a move, completion, and last
`_set_values(conn, me, who, task_id, changes.fields)`:

- `editing.require(conn, me, task_id, Action.TASK, VALUES)`: the rule's sentence on a 403.
- `shown = {f.id: f for f in fields.of_task(conn, me.id, task_id)}`: the columns of every home
  the caller can see, the same list `shape.task_detail` turns into `fields` and `field_ids`.
- Per key: not in `shown` → `Invalid(f"fields: {field_id} isn't one of this task's fields.")`.
  Otherwise before, `fields.set_value(conn, task_id, fld, _raw(value))`, after, and
  `activity.task(…, f"field:{fld.id}", before, after)`. `activity.task` skips equal values.
- `_raw` turns JSON into the editors' text: `None` → `""` (clear), a dict → its `id`, a list →
  ids comma-joined, `bool` refused, else `str(value)`.
- `fields.set_value` checks by type (`_clean`): text ≤ 1000, a number via `parse_number`, a
  date, a wall-clock datetime, a select's option by id (`_option_id` refuses another field's
  option and an archived one with "That isn't one of this field's options."), a person by id.
  A multi select replaces the whole set.

Every refusal raises inside the one transaction, so the task's other edits and every log row
roll back. R2's "nothing changes, nothing is logged" already holds for ids; it has to keep
holding for names and labels, which it does as long as resolution raises inside the same
write.

`schemas.TaskChanges.fields` is `dict[int, Any]`: msgspec turns the JSON key `"12"` into 12 and
refuses `"Stage"` with a 400 before the handler runs.

## 2. Keys: a field's id or its name as `field_ids` shows it

`shape.field_map(shown, values)` names a field by its name, and a second field with the same
name `Name #<id>`. Built from the same `fields.of_task` list, it gives exactly the
`field_ids` that `get_task` and the PATCH's answer show. So the key lookup is:

1. the key is all digits and is the id of a field in `shown` → that field (ids work exactly
   as today);
2. else the key is a name in `field_map(shown, {})[1]` → that field;
3. else refuse with today's sentence, `fields: <key> isn't one of this task's fields.`

A field named with digits only ("2026") and some other shown field with id 2026 is the one
clash: the id wins, and the name-keyed field stays reachable by its own id. That keeps every
id-keyed request meaning what it means today.

A caveat the tool and route docs state: `list_tasks` builds `field_ids` from the project's
column order, while `get_task` builds it from all visible homes. With two shown fields of one
name, which one is plain `Name` can differ between the two answers. The key resolves against
the task's own `field_ids`, the ones `get_task` and the update's answer show. R8 stops the API
from making such a pair; the web still can.

`TaskChanges.fields` becomes `dict[str, Any]`. JSON keys are strings already, so every request
that works today still parses, and `"12"` still means field 12 by rule 1.

## 3. Select values: an option's id or its label

Per value of a single select, and per item of a multi select's list:

- an `int`, or a `{id, …}` dict (today's form) → that id, checked by `_option_id` as today;
- a `str` that is all digits and is the id of one of this field's options → that id (today a
  string id works, so it keeps working);
- any other `str` → a label. Compared after collapsing spaces, ignoring case
  (`casefold()`), against the field's **live** options (`fields.options(conn, fld.id)`).
  One match → its id. None → refuse; if an archived option has that label, say it's archived.
  More than one → refuse, saying to use the id. Two live options can share a label: the
  web's `add_option` and `update_option` don't stop it.

Labels then reach `fields.set_value` as ids, so the type check, the multi-select replace and
the log are unchanged. `activity.raw` logs option ids, as now, so a task's history reads the
same whichever way the value was given.

A person stays an id (non-goal): `int`, `{id, …}` or a digit string, as today.

## 4. Answers that name the key (R2)

Every refusal raised while setting one key's value is re-raised as
`fields: <key>: <reason>`, with the key as the caller sent it:

- `fields: Stage: no option is labelled "Bloom".`
- `fields: Stage: "Seed" is archived.`
- `fields: Stage: more than one option is labelled "Seed"; give its id.`
- `fields: Hours: That isn't a number.` (the type check's own sentence)

The unknown-key sentence keeps today's form. The rule's refusal (no right to change the task's
values) stays the 403 with `editing`'s sentence. It is asked once, before any key, so it names
no key. On the MCP, `tool()` turns both into tool errors carrying the same sentence.

## 5. MCP: `update_task(fields=…)`

Add `fields: dict[str, Any] | None` to the tool, described for the model. Pass it through
`_given(…)` into `msgspec.convert(changes, schemas.TaskChanges)`, as for every other argument.
`clear` keeps its five names: a field is cleared by `null` in the map. `update_task` is already
`destructive=True` (it can overwrite and clear), which fits values.

## 6. Tests this needs

- By name, by id, by label, a multi select by labels (replacing the set), `null` clears: one
  `field:<id>` history row each, `via_api` 1, through both surfaces.
- Refusals, each leaving `iterdump()` and the `activity` count unchanged and naming the key: an
  unknown name, an unknown label, a duplicate live label, an archived option by label and by id,
  a wrong-type value, a title edit in the same request (rolled back), and Cy without the right
  (403, the rule's sentence).
- A pin that an id-keyed body and a digit-string option id still work exactly as today.
