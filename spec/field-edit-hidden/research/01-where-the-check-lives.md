# 01 — Where the library check lives

**Question.** Should a field outside a person's library be turned away by the routes
(`src/cairn/web/routes/fields.py`), or by the rules underneath them (`src/cairn/db/editing.py`,
`src/cairn/db/visibility.py`)? Both of those are on the human-gate list.

## What the code says

- A field's dialog and its options are reached only through six handlers in
  `routes/fields.py`: `edit_field`, `update_field`, `add_option` (`/f/…`) and `update_option`,
  `archive_option`, `move_option` (`/o/…`). Each resolves its id through `field_or_404` or
  `option_or_404`, then asks `editing.require(…, Action.FIELD, …)`.
- `field_or_404` checks only that the field exists and isn't archived (`fields.get`).
  `option_or_404` checks that the option and its field exist.
- The library is already one function: `fields.usable(conn, user_id, field_id)`, the person
  made the field or a project they can see shows it, and it isn't archived. It is the
  definition `docs/api.md` gives (`GET /fields`) and the GOAL quotes. `/api/v1` and the MCP
  already ask it before adding a field (`api/fields.py`, `add_field_to_project`), and the "+"
  dialog asks it (`add_column`).
- `editing.can_edit(…, Action.FIELD)` answers *who may change* a field. It is read by the routes
  and, through `http.settle` and the `can_edit(id, "field")` template global, by the list's
  column menu and the picker (`projects/list.html`, `fields/picker.html`). The goldens under
  `tests/golden/rows/` hold those answers.

## Options

**A. The routes resolve the field through the library first.** `field_or_404` takes the person
and answers 404 unless `fields.usable` holds; `option_or_404` resolves its field the same way.
The editing rule then runs only for a field the person can reach, exactly as today.

- Touches one file, outside the human-gate list. No template, golden or API answer moves.
- A field in the library keeps every answer it has today (R4) by construction: the new check
  passes for it and the code after it is unchanged.

**B. The editing rule asks the library first.** `Action.FIELD` would answer False for a field
outside the library.

- It would still answer 403, not 404: the routes would need the check of option A anyway.
- It changes `can_edit` for fields, which the templates and the goldens read; the GOAL's
  non-goals keep the rule as it is ("Changing who may edit a field").
- `editing.py` is on the human-gate list, so it raises the cycle's review cost for no answer A
  doesn't already give.

**C. Visibility grows a field helper.** `visibility.py` holds the projects-and-tasks rule; the
library is defined in `fields.py` (`usable`) and already used from there by three surfaces.
Moving it would be a refactor, not this fix.

## Recommendation

Option A. The rule stays in one place (`fields.usable`), the routes ask it before the editing
rule, and the walk over every registered `/f/` and `/o/` route (R7) holds any route added later
to the same answer. `editing.py` and `visibility.py` are not touched, so the high-blast-radius
trigger does not fire.

## Probed on the base

A throwaway test (kept out of the tree, under `.local/`) drove each route for a person who sees
Conference but not a private project, and for an admin, against a field only a private project
shows and a field no project shows:

- The R1–R3 tests and the walk drafted for this cycle fail on the base; the R4 test passes
  there.
- `/api/v1` and the MCP answered adding such a field, and setting a value keyed by it, exactly
  as a missing id, for both people (R5, R6 hold on the base).
- The project- and task-path routes the GOAL leaves out (`/p/{id}/fields/{id}/…`,
  `/t/{id}/fields/{id}…`, and `POST /p/{id}/fields` with a `field`) answered such a field
  exactly as a missing one, for both people, on both kinds of request. No new seed.
