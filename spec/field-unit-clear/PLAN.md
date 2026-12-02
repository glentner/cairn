# PLAN — A number field's unit can be cleared

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). There is no research fan-out (lean
> path); the prototype that proved the design is [`research/prototype.patch`](research/prototype.patch).
> Every design element traces to a GOAL R-ID.

## 1. Summary

`update_field` merges the cleaned settings back over the stored ones, and `clean_settings`
says "no unit" by leaving the key out, so the merge brings the stored unit back. The fix stops
that outer merge for a number: its cleaned settings, built from the stored settings with the form
over them, are already all of its settings, so they replace the stored ones. One phase, two
source files, one new test module; no migration and no template change.

## 2. Design

**Cause, confirmed.** In `src/cairn/web/routes/fields.py`, `update_field` builds

```
settings = {**fld.settings, **fields.clean_settings(fld.type, {**fld.settings, **data})}
```

The inner merge (stored settings, then the form) is right: it is what keeps places and unit when
a save leaves them out (R5, R7). `clean_settings` in `src/cairn/db/fields.py` returns a number's
`precision` always and `unit` only when it is non-empty after stripping. The outer merge then lays
that over the stored settings, and a stored `unit` survives wherever the cleaned one is absent. A
probe on the base (`fe476d5`, in a throwaway copy) reproduced it: `{"precision": 1, "unit": "h"}`
plus a form with `unit=""` or `unit="   "` stays `{"precision": 1, "unit": "h"}`, with a 204 and no
log entry. Nothing else writes a field's settings on update; `/api/v1` and the MCP only create.

**Fix, in `update_field`:**

```
settings = fld.settings
if fld.type == "number":
    settings = fields.clean_settings(fld.type, {**fld.settings, **data})
```

with a comment saying why: a number's cleaned settings are all of its settings, and no unit is no
`unit` key, so they replace the stored ones rather than merge over them.

- A number's settings are exactly `precision` and `unit`: every writer goes through
  `clean_settings` (the web's create and update, `/api/v1` and the MCP's `create_field`), and the
  `cairn fixtures` command passes only those two keys. So nothing a number stores is lost by
  replacing.
- Any other type keeps its stored settings untouched, as the outer merge did (`clean_settings`
  returns `{}` for them, and `{**stored, **{}}` is `stored`). This keeps R8's "other settings
  behave as today" true even for a field whose settings aren't `{}`.
- No unit stays **no key**, not `"unit": null`. That is the representation a field created without
  a unit has (§ Invariants 3: one representation per kind of value), and `Field.unit` reads a
  missing key as `""`; a stored `null` would read as the text `"None"`. The log's `after` is then
  `old.settings.get("unit")`'s None, the same null a unitless field shows (R2).
- The activity rows are unchanged code: `update_field` already logs `unit` as
  `(old.settings.get("unit"), new.settings.get("unit"))` in the same transaction, and
  `activity.field` writes nothing when before equals after. A real change now reaches it.

**In `src/cairn/db/fields.py`,** `clean_settings` keeps its code. Its docstring changes to state
the contract `update_field` now relies on: it returns a number's whole settings, with the unit
left out when empty, which is how a number has none.

**Tests,** in a new module `tests/test_field_unit.py`, reusing `fields_world` (Hours: a number,
one place, in h, a column of Conference) and `Surface` from `tests/test_field_tools.py`, and
`entries` from `tests/test_field_activity.py`. Sections are named by behaviour: emptying the
unit; saves that leave the unit alone; places and the rest as they were. No list HTML changes, so
the goldens stay as they are (the prototype's full suite, `test_row_html.py` included, is green).

**Docs.** No page changes: the dialog already offers the unit as optional, and `docs/api.md` and
`docs/mcp.md` already say a number with no unit lists it as null. This fix makes the dialog do
what both already describe.

### Requirement → design map

| R-ID | Design element(s) that satisfy it | Test (fails on base, or pin) |
|------|-----------------------------------|------------------------------|
| R1 | `update_field` replaces a number's settings with the cleaned ones, so an emptied unit leaves no `unit` key; the list, pane and dialog read `Field.unit` as `""`, `/api/v1` and the MCP list `unit or None` | `test_emptying_the_unit_shows_bare_numbers_everywhere`: fails on base |
| R2 | Unchanged logging in `update_field` now sees `("h", None)` and writes one `unit` entry | `test_emptying_the_unit_logs_it_going_to_none`: fails on base |
| R3 | `clean_settings` already strips the unit; both tests above run with `""` and `"   "` | the `spaces` case of both: fails on base |
| R4 | The dialog posts the same unit back; cleaned equals stored, so no `unit` entry | `test_a_save_that_keeps_the_unit_keeps_it`: pin |
| R5 | The inner merge (stored, then form) still feeds `clean_settings`, so a missing unit is the stored one | `test_a_save_with_no_unit_keeps_it`: pin |
| R6 | Cleaned `{precision: 0}` equals stored; `activity.field` skips None to None | `test_emptying_an_empty_unit_changes_nothing`: pin |
| R7 | `clean_settings`'s places rule is untouched: `""` reads as 0, a missing one comes from the stored settings | `test_places_sent_empty_are_zero_and_places_not_sent_are_kept`: pin |
| R8 | `clean_settings`'s unit rule and refusal are untouched; non-number fields keep stored settings | `test_setting_replacing_and_refusing_a_unit_as_before`: pin |

R1's test checks every surface the GOAL names: as Ada (an editor: the input, its `fval__unit`
span and its `aria-label`) and as Cy (a viewer: the number as plain text) in Conference's list and
the task's pane, the dialog's unit box, and `list_fields` through both `/api/v1` and the MCP. It
asserts the unit is there before the save, so a green run can't come from a page that never
showed it.

## 3. Invariant gate (AGENTS.md constitution check)

Walked before design (gate #1) and against the drafted design (gate #2). No path on the
high-blast-radius list is touched, so no research trigger fires.

- **§ 2 Editing and the activity log.** `update_field` still calls `editing.require(…,
  Action.FIELD)` before writing, and its `field_activity` rows stay in the same `db.write()`
  transaction as the change. The fix makes a change that was silently dropped reach the log; the
  log's shape is untouched (GOAL non-goal). No template reads rights differently.
- **§ 3 The database.** The write stays inside `with db.write()`; validation runs before it, as
  now. No schema change, no migration. "No unit" keeps its one representation, the absent key.
- **§ 1 Visibility.** `field_or_404` still answers an invisible field as missing; unchanged.
- **§ 7 The MCP / § 2 API keys.** Not touched: they only read the stored settings.
- **§ 8 The interface.** No template or static change.
- **§ 9 Tests.** The new tests use `tests/test_editing.py`'s made-up people and per-test data
  directories; no golden changes.
- **Conventions.** Comments say why; no spec ids in `src/` or `tests/`; no doc page changes (see
  Docs above); the module docstring of the new test file says what it is for.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The phase gate scans **added lines** for spec ids (`verify/no-spec-ids.sh`), not the whole of `src` and `tests` with `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests` as the run's brief words it | `main` already holds one id in a comment, `tests/test_field_tools.py:35` ("GOAL R3 and Q5", from `fe476d5`), so the whole-tree check is red on the base and on every phase of this cycle | Rewording that comment here touches a file outside the GOAL, and every sibling cycle on the same base would make the same edit and collide at rebase; excluding the file by pathspec blinds the check to it for good. Open question 1 asks the foreman to rule |

No row bends an R-ID. Read against R1 to R8: the deviation is about the gate, not the behaviour.

## 4. Rabbit holes (resolved)

- **Is the seed's cause the cause?** → Yes. The probe above reproduced it on the base, and the
  prototype's fix alone turns the four failing tests green.
- **Does replacing a number's settings drop anything?** → No: every settings writer goes through
  `clean_settings`, which emits only `precision` and `unit`; non-number fields keep the stored
  settings unchanged.
- **Null or absent for no unit?** → Absent. A stored `null` would make `Field.unit` render
  `"None"` and would differ from a field created without a unit.
- **Does the log need changing?** → No. `activity.field` already writes `before` and `after` as
  JSON and skips equal pairs; `old.settings.get("unit")` is None for an absent key.
- **No adversarial review.** The deliverable isn't gate-shaped (trigger 3 doesn't fire); the one
  gate script drafted here was dry-run green on the prototype and red on a planted `# R1` line.

## 5. Risks & open questions

1. **Open, for the foreman: the spec-id check is red on `main`.** `! git grep -nIP
   '\b[RPQ][0-9]+\b' -- src tests` fails on `fe476d5` itself, at `tests/test_field_tools.py:35`.
   This plan's gate scans only the cycle's added lines (deviation row). Recommendation: reword that
   one comment on `main` once (a `[test]` commit, or folded into whichever cycle lands first), and
   keep the added-lines scan for the sibling cycles until it lands. Siblings planned with the
   whole-tree form will be red on it too.
2. **Suite time.** Measured with `--junitxml` on a loaded host: base 612 tests, 87.5 s; prototype
   622 tests, 94.2 s. The new module's ten cases sum to 2.8 s, about 3 % of the base; the rest of
   the wall-clock gap is host noise. Under the 10 % flag.
3. **The browser's `change` event.** The dialog posts on `change`, which fires when the emptied
   box loses focus. The GOAL confirms the dialog posts `unit=""`; the smoke doesn't open this
   dialog, so the one end-to-end check is a human's (§ 6).

## 6. Verification strategy

- **Tests:** `tests/test_field_unit.py` as mapped above; the four cases for R1 to R3 fail on the
  base at their post-save assertion (preconditions held), and all ten pass with the fix.
- **Gate:** the profile's full verify, then `sh spec/field-unit-clear/verify/no-spec-ids.sh`.
  The prototype ran the full verify green (ruff, 622 tests, smoke 13/13).
- **What no gate can see**, a human checklist item in P1: on a dev server, open a number field's
  dialog from a project's list, set a unit, then empty the box and tab away; close the dialog and
  see the list redraw with bare numbers, and the task pane likewise.

---

*No `research/00-digest.md`: lean path, no fan-out. Evidence: [`research/prototype.patch`](research/prototype.patch).*
