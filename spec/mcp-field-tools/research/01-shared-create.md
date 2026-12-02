# 01 — What `create_field` shares with the web's "+" dialog

Read against the tree this cycle lands on: `main` plus `fix/field-library-activity` (cycle 1),
whose `src/cairn/web/routes/fields.py` logs a created field and its options.

## 1. What the "+" dialog does today (cycle-1 tree)

`routes/fields.py::add_column` (POST `/p/{id}/fields`), in this order:

1. `project_or_404(db.read, …)`: 404 for a project the viewer can't see.
2. `editing.require(db.read, me, project_id, Action.PROJECT, COLUMNS)`: 403, "Only this
   project's editors can change its columns."
3. With `field` in the form: `_int` and `fields.usable(…)`, else `Invalid("Pick a field to add.")`
   (a 400 in the dialog). Then, in one `db.write()`: `fields.add_column` (False when the
   project already shows it) and, only when it added, `activity.project(…, "column", None,
   {"field": id})`.
4. Otherwise a new field: `fields.clean_settings(kind, data)` (places 0–6, unit ≤ 8, `{}` for a
   type that isn't a number, so the dialog's places and unit are ignored there), `_labels(text)`
   (one per line, spaces collapsed, blanks and repeats dropped silently, case-sensitive). Then
   in one `db.write()`: `fields.create` (type in `TYPES` else "Pick a kind of field.",
   `clean_name`), `fields.add_option(…, COLOURS[i % 12])` per label (refuses the 101st),
   `_created(conn, who, field_id, option_ids)` (cycle 1: one `created` row for the field and
   one per option, in `field_activity`), `fields.add_column`, and
   `activity.project(…, "column", None, {"field": field_id})`.
5. `tasks.Invalid` anywhere redraws the dialog with the message; a raise inside the write rolls
   back the field, its options and every log row.

`who = actor(request)`; on the web `via_api` is false. `Actor(user_id, via_api=True)` is what
the MCP's `Caller.who` and the API's `actor(request)` give for a bearer token.

## 2. The parts, and which belong to which surface

| Part | Web | API / MCP | Shared? |
|---|---|---|---|
| Visibility (404) | `project_or_404` | `project_or_404` (path or body id) | already one function |
| The rule (403) | `editing.require(…, Action.PROJECT, COLUMNS)` | the same call | already one function; `COLUMNS` is the shared `what` |
| Name | `clean_name` inside `fields.create` | the same | already one function |
| Type | `fields.create` refuses one not in `TYPES` | the same, but the API names the choices (from `TYPES`, so `team-field`'s eighth type joins by itself) | the check is one dict |
| Places, unit | `clean_settings`; ignored off a number | `clean_settings`; refused off a number (Q5's spirit: refuse, don't drop) | `clean_settings` |
| Options | `_labels`: drops blanks and repeats silently | refused with the reason (Q5 (a)), colours from `COLOURS` or round the wheel | **no**: the parse differs by ruling |
| Duplicate name | allowed (non-goal) | 409 (R8) | **no**: API-only by ruling |
| Create, options, logging, column | the body of step 4 | the same steps | **yes: extract** |
| Add a library field, logging | step 3's write | the same write; `usable` failing is a 404 on the API (R6), a 400 in the dialog | **yes: extract the write** |

So what must live in one place is the write itself: create the field, add its options in
order with their colours, log the field and each option (`_created`), show it as the last
column, log the column. And for adding: show it, and log only when it was added.

## 3. Proposed extraction (in `routes/fields.py`, beside cycle 1's `_created`)

```python
def make_field(conn, who, project_id, *, name, kind, settings, options, created_by) -> int:
    """A new library field, its options in order with their colours, logged, shown as the
    project's last column, logged. The caller has asked the rule and cleaned the input."""


def show_field(conn, who, project_id, field_id) -> bool:
    """Show a library field as the project's last column and log it; False (nothing logged)
    when the project already shows it."""
```

- `options` is `list[tuple[str, str]]`, label and colour. The web builds it from `_labels` and
  `COLOURS[i % len(COLOURS)]`, so the web's behaviour and its cycle-1 log rows are unchanged.
- Neither helper calls `editing.require`. The codebase asks the rule at the route or the
  action, before the write or first inside it (`write.add_task`, `write.add_section`), and
  `tests/test_editing.py` walks routes, not helpers. Putting the call inside the helper would
  make the web ask twice, and would make the API ask after its own validation, giving a
  non-editor a 400 for bad options before the 403.
- Precedent for the API importing a web route module's helpers: `api/write.py` already imports
  `VALUES` from `routes.fields`, `created`, `moved`, `place`, `require_changes` from
  `routes.tasks`, and `clean_project` from `routes.projects`.
- Alternative rejected: moving the helpers into `cairn.db.fields`. Cycle 1's PLAN keeps
  `cairn.db.fields` free of logging ("the code that makes a change writes its row"), so
  `cairn fixtures` writes no entries.

## 4. The API's order

`create_field`: msgspec's body check (400, before the handler, as on every route) →
`project_or_404(body.project_id)` (404) → inside one `db.write()`: `editing.require` (403) →
the API's clean (400: type, name, places and unit, options) → duplicate name (409) →
`make_field`. `add_field_to_project`: `project_or_404` (404) → inside one write:
`editing.require` (403) → `fields.usable` else 404 (R6) → `show_field`. The 404 for a field
comes after the 403 for the project, so someone who can't edit the project learns nothing
about the field id they sent; someone who can gets "not found" for a field outside their
library, as for one that doesn't exist (§ 1).

## 5. Limits the API inherits

- `OPTIONS_MAX` = 100 is checked by `fields.add_option` against the stored count. The API
  checks the list's length first, so the reason is given before anything is written; the
  stored check stays as the backstop and rolls back.
- `NAME_MAX` = `LABEL_MAX` = 60, `UNIT_MAX` = 8, `PRECISION_MAX` = 6, from `cairn.db.fields`.
- Labels are cleaned by `clean_name(label, "An option")`; the API compares repeats on the
  cleaned label, ignoring case, as R8 compares names.
