# 00 — Digest: the decisions the four briefs settle

Briefs: [01 grouping and the API](01-grouping-and-api.md), [02 the list and the add rows](02-list-and-add-rows.md),
[03 folds and drag](03-folds-and-drag.md), [04 tests and the smoke](04-tests-and-smoke.md). Each
line below is one decision; where two briefs differ, the resolution is stated.

## The model

- **A new module, `cairn.db.grouping`**, beside list-sort's `cairn.db.ordering` and shaped like
  it: `Group` (`none`, `team`, `assignee`, `field:<id>`), `choices`, `parse`, `resolve`,
  `current`, `split`. `fields.GROUPABLE = ("single_select", "person", "team")` (01 § 1).
- **One refusal sentence**: `group: "<as sent>" isn't one of this list's groupings.`, from the
  request text and the live columns only, raised as `tasks.Invalid` (01 § 1, R11).
- **`field:<id>` by a regex over ASCII digits**, stored canonical (01 § 1).
- **Order**: the flat view sort (`ordering.ordered`), then section, then lane place, each step
  stable. Lane place: option index (archived options included) for a single select; `(casefold
  name, id)` otherwise; "No value" last (01 § 3).
- **No new query** for team, assignee, person and team-field lanes (the rows and `values_of`
  carry names and colours); one `fields.options(…, archived=True)` read for a single select
  (01 § 2).
- **Code vocabulary "lane"**, and the list context's `groups` (which means sections) is renamed
  `sections` (01 § 3, 02 § 1, 03 open questions). The HTML doesn't change.

## Stale groupings (R9)

- 01 recommends falling through to the project's default when a person's own grouping is stale,
  as list-sort does for a sort. **Resolved the other way:** R9 says the list renders ungrouped
  when "the view's grouping" names a field no longer groupable, and the GOAL defines the view's
  grouping as the person's own choice, else the default. A stale own grouping is therefore
  ungrouped. The plan follows the GOAL's words; it is stated in PLAN § 2 for the sign-off.
- **Ruled at plan sign-off (2026-12-01), superseding the line above:** a stale own grouping falls
  back to the project's default, and a stale default to none, as 01 recommended and as
  `list-sort` does for a sort. GOAL R9 is reworded with a Clarification.

## The API

- `group` member on each task of `GET /projects/{id}/tasks` and `list_tasks`: `{key, id, name}`;
  `null` for "No value"; **absent** when the answer is ungrouped and on every other read (01 § 4).
- An empty `group=` is a 400 like any other bad value (01 open question).
- Edits stay to `list_tasks` (signature, docstring, call), `project_tasks`' parameters,
  `tasks_of_project`'s body, `schemas.py`, `shape.task_list`, and the two docs rows plus one
  paragraph (01 § 4).

## The page

- Lanes render inside `section.html`; ungrouped renders today's body verbatim (02 § 1).
- Lane header: an `h3` holding one full-width fold button: chevron, value (a new
  `components/lane_value.html`: option or team pill, `person_chip.html` with no actions, or "No
  value"), count. `team_field.html` is the pane's select and is not reused (02 § 1).
- No section count is added (02 § 2).
- The add row in a lane posts hidden `group` and `value`; the route parses before the write and,
  inside it, asks `ASSIGN` or `TASK` on the new task and logs `created` plus the value; a refusal
  rolls the write back (02 § 3).
- **Who sees a lane's add row** — 02 offered a new function in `editing.py` or the page's
  `project` answer alone. **Resolved:** the page's settled `project` answer (as
  rights-before-render's extension point says), combined in Python with the value's validity
  (an archived option or a disabled person can't be set by anyone), plus a test that pins B19's
  equivalence (a project editor of P may `ASSIGN` and `TASK` on a task just made in P) for every
  person in a matrix, so a split of the rule turns a test red before a page can offer an add row
  the route refuses. No edit to `editing.py` (a human-gated path) for an equivalence a test can
  hold. PLAN deviation row 1.
- Every lane gets an add row, the loose block's lanes included (R6 says each group); ungrouped,
  the loose block keeps today's rule.

## Folds

- Store keys `section_folds` and `group_folds`, list state, per list-sort's extension (03 § 2).
- `POST /p/{id}/view/fold` with `section`, optional `lane`, `folded=1|0`; 204; visibility only;
  one entry set or unset through `views.mark`, reading on the write connection (03 § 2).
- Toggles post from `cairn.js` (no `hx-post`), so `edit_controls` needs no new exemption and the
  ungrouped section markup is unchanged (02 § 6, 03 § 3). The section keeps `data-section-id`;
  only lanes carry `data-fold`.
- Folds are drawn by the server; the `onLoad` re-apply goes; `cairn:folded` is removed once.
- A deleted section's id is stripped from every person's folds for that project in the delete's
  write, because SQLite reuses the highest id (03 § 2, probed).
- Quick-add's unfold is posted too (03 § 2).

## Drag

- One Sortable group per value, `tasks:<key>:<value|none>`; lane neighbours are enough for
  `tasks.move` (20,000 simulated drops, none out of lane order); `move_task` is unchanged, no
  server value check (03 § 4).
- An empty section accepts any `tasks:` group, so it stays a drop target while grouped (03 open
  question). PLAN deviation row 3.
- An emptied lane stays until the list redraws; lane counts are recounted in the browser after a
  drop or an add (02 open question, 03 § 5).

## Tests and timing

- Three modules: `tests/test_list_groups.py` (model, API, MCP), `tests/test_group_view.py` (page,
  add rows, control, view-only, R14), `tests/test_group_folds.py` (folds and moves) (04 § 1).
- R14 imports rights-before-render's `statements` spy: equal rights counts grouped and ungrouped,
  and flat totals from N = 2 to N = 40 as lanes multiply (04 § 3).
- No migration; a gate checks nothing under `src/cairn/db/migrations/` changes (04 § 2).
- Smoke step 15, `tests/browser/grouping.py`, 127.0.0.1:8795 (04 § 4).
- Cost: pytest +7–11 s; smoke +12–18 s on the build host, +16–25 s in CI (04 §§ 4, 6).
