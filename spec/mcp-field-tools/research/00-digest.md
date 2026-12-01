# 00 — Digest: the decisions the briefs settle

Four briefs, read against `main` + `fix/field-library-activity` (cycle 1). Trigger 2 fired: the
change touches `src/cairn/web/mcp.py`, on the high-blast-radius list.

| # | Brief | Settles |
|---|---|---|
| 01 | [shared-create](01-shared-create.md) | what `create_field` shares with the "+" dialog |
| 02 | [values-by-name](02-values-by-name.md) | keys by name, options by label, refusals that name the key |
| 03 | [mcp-api-surface](03-mcp-api-surface.md) | the 409, tool schemas, annotations, routes |
| 04 | [tests-and-smoke](04-tests-and-smoke.md) | fixtures, the route walk, pins, smoke step 13, timing |

## Decisions

1. **Share the write, not the parse.** `routes/fields.py` gains `make_field` (create, options,
   cycle 1's `_created`, the column, its `column` row) and `show_field` (the column and its
   row, only when added). The web's `add_column` and the API both call them. The rule is asked
   by each route or action before the helper, as everywhere in the codebase (01 § 3). Option
   parsing and the duplicate-name check stay per surface, because Q3 and Q5 rule them
   differently from the web's non-goal behaviour.
2. **The rule comes first in both new write actions**, before any 400, 409 or "already
   shown" no-op. The route walk needs it (03 § 4, 04 § 2). Order: `project_or_404` → the rule
   → (add) `usable` else 404 → clean (400) → (create) duplicate (409) → write. 01 suggested
   `usable` before the rule and 03 suggested the same; the design puts the field's 404 after
   the project's 403, so a non-editor learns nothing about the field id. Both orders pass the
   walk, whose field is in Bo's library.
3. **409 is `Taken(tasks.Invalid)`** with its own handler in `api/__init__.EXCEPTIONS`. The MCP
   passes it through with no new arm. `ClientException(409)` would be masked on the MCP (03 § 1).
4. **`TaskChanges.fields` becomes `dict[str, Any]`.** This is required, not cosmetic: the MCP
   can't pass JSON's string keys through `dict[int, Any]` (03 § 2). Digit keys that name a
   shown field's id are that field first, then names, so every id-keyed request means what it
   means today (02 § 2). No existing test pins the int-only form (04 § 3).
5. **Labels** are matched with spaces collapsed and case ignored, against live options; none,
   several or only an archived match are refused, and the refusal names the key as
   `fields: <key>: <reason>` (02 §§ 3–4).
6. **Tool schemas.** `type` and `colour` are strings with a schema `enum` from `fields.TYPES`
   and `COLOURS`, checked by Cairn at run time, so both surfaces answer the same sentence and
   `team-field` extends `TYPES` only. `options` is `list[str | Option]`, `Option` a TypedDict
   that keeps unknown keys. `_invalid`'s regex widens to nested paths (03 § 2).
7. **Annotations.** A plain `@tool` already sends `destructiveHint: false`. `tool()` gains
   `idempotent` for `add_field_to_project`. `list_fields` is read-only (03 § 3).
8. **Module.** `src/cairn/web/api/fields.py`, as `api/attachments.py` is an area's module.
   03 warned of a name clash with `cairn.db.fields`. It doesn't arise, because no module
   imports both under one name: `write.py` keeps `cairn.db.fields` and never imports the new
   module.
9. **Tests.** A new `tests/test_field_tools.py` with a `surface` fixture over
   `test_editing.api_for` and `test_mcp.Session`, and a `fields_world` fixture. Other pins:
   two `bodies` in the route walk, `TOOLS` in `test_mcp.py`, and the smoke's tool count (04).
10. **Smoke.** Step 13 is extended on step 12's `Speaker travel` project and step 4's
    library, with screenshot `13-mcp-fields`, at an estimated 2–3 s (04 § 4).
11. **Timing.** About 50 new test items at 0.15–0.19 s: +8–12 s on a 31–35 s suite. Flagged for
    a human (04 § 5).

## Questions checkpoint

Nothing the design can't carry. Three readings go to the sign-off as PLAN § 3 notes: labels
ignore case, places or a unit off a number are refused, and an id key wins over a digit name.
