# 02 — The write path, activity, history, `/api/v1` and the MCP

Read on `origin/main` at 0b5510a. Scope: how a `milestone` yes/no is set, logged, shown in the
history and carried by the API and the MCP. Not the templates' look, not the count SQL.

## Verdict

`milestone` is one more task column edited through the existing path: `tasks.clean` /
`tasks.update` → `activity.task_edits`. The web needs no new route (`POST /t/{id}`), the API no
new route (`PATCH /tasks/{id}`, `POST /projects/{id}/tasks`), the MCP no new tool. About
**25–30 production lines** plus about 8 lines of docs. **One real risk:** `require_changes`
asks B19 only for the keys it lists, so a key `clean` accepts but `CONTENT` omits is written
with no rights check (below, D2).

## Decisions, with anchors

**D1. The web write rides `update_task`.** `routes/tasks.py:285-297`: `task_or_404` →
`require_changes(db.read, …, data)` → `tasks.update` + `activity.task_edits` in one
`db.write()`. The form is `dict[str, str]`, URL-encoded (`web/http.py:40`). `tasks.clean`
(`db/tasks.py:426-465`) keeps only the keys it knows; `tasks.update` (`:468-486`) writes them
with `updated_at`. `task_edits` (`db/activity.py:100-109`) writes one row per stored key, and
`activity.record` (`:58`) skips a row when before equals after, so writing the same value again
leaves no activity. It still bumps `updated_at`, as every field does today (accepted precedent).
After `list-region-refresh`, `update_task` answers `redraw(request, db.read)` (its PLAN § 2,
"Every change answers the page"), so the row's diamond redraws with no milestone-specific code.

**Request shape for the toggle.** Use a button that sends both states explicitly. Two
precedents do this: `components/done_button.html:12` and `check.html:11` (`hx-vals='{"done":
"{{ 0 if … else 1 }}"}'`), and `admin/people_table.html:20`:

```html
<button type="button" hx-post="/t/{{ detail.id }}" aria-pressed="…"
        hx-vals='{"milestone": "{{ 0 if detail.milestone else 1 }}"}'>…</button>
```

htmx merges in the pane wrapper's `hx-vals` (`from: pane`, `p`, `mine`;
`task_detail.html:19-20`). **Not** a native checkbox: form encoding omits an unchecked box,
so unmarking would send no key and change nothing.

**D2. Rights: add `"milestone"` to `CONTENT` (`routes/tasks.py:477`), and close the hole by
construction.** `require_changes` (`:481-491`) asks `Action.TASK` only `if any(key in changes
for key in CONTENT)`. If a key is added to `clean` but not to `CONTENT`, a POST of
`{"milestone": "1"}` alone is stored with no rights check. The route walk would not catch this,
because its form always carries `title` (`tests/test_editing.py:796-817`), which already asks.
Recommended (+3/−1 lines): put one tuple `tasks.EDITABLE` beside `clean`, naming every key it
takes, and make `require_changes` ask `Action.TASK` for any `EDITABLE` key not in
`ASSIGNMENTS`. Then a future column can't skip the rule. The API's `change_task` calls the same
function (`web/api/write.py:107`). The API's `add_task` needs nothing: it already requires
`Action.PROJECT`, and a project editor of a home has `Action.TASK`
(`tests/test_editing.py:887` pins that).

**D3. The DB write and the log's value form.** In `clean`, accept `True/False/1/0/"1"/"0"` and
store a `bool`. Refuse anything else with `Invalid` (400 through `_refuse`, `routes/tasks.py:529`).
sqlite3 binds the bool as 0/1. Field key: `"milestone"`. Log values as **JSON booleans**, as
`completed` does (`routes/tasks.py:309`, `api/write.py:117-119`), and as `trashed` and the
project's `archived` do. Catch: `task_edits` logs `before[name]` raw from the row, so the log
would read `0 → true`. Fix it with one line in `task_edits`: use `bool(before[name])` when the
stored value is a `bool`. Equality already holds (`0 == False`), so the no-op skip is
unaffected.

**D4. History.** `history._describe` (`web/history.py:111-166`) gets one case
(+2 lines, no `LABELS` entry):

```python
case "milestone":
    return ("marked it a milestone" if after else "unmarked it as a milestone"), None, None
```

The tone matches two existing pairs: `"completed it"` / `"reopened it"` (`:133`) and
`"moved it to the trash"` / `"took it out of the trash"` (`:135`). Avoid "made it a task
again": a milestone *is* a task (GOAL, Concept).

**D5. Not `RESTORABLE` (recommended, 0 lines).** `restorable()` (`history.py:107`) reads
`activity.RESTORABLE` (`activity.py:32-34`). `put_back` (`history.py:220-244`) restores a
column only if it is in `history._COLUMNS` (`:33`), by calling `tasks.update` with the logged
`before`. With D3's `clean` taking JSON booleans, opting in would cost two set entries (both
tuples), a "restored" wording in D4, and a test. Leave it out: the pane's own control undoes a
mark, for everyone with `Action.TASK`, which is wider than `Action.RESTORE`. Restore would add
nothing. The plan may opt in for symmetry with `completed`; either is cheap.

**D6. `/api/v1`** (`web/api/schemas.py`, msgspec; requests are `forbid_unknown_fields=True`):
- `NewTask` (`:22-29`): `milestone: bool = False`.
- `TaskChanges` (`:32-47`): `milestone: bool | UnsetType = UNSET`. This is `completed`'s shape
  (`:43`): an absent key is `UNSET` (left alone), and `null` is refused ("Expected `bool`", as
  `tests/test_api.py:465` pins for `completed`). There is no clear, which is right for a yes/no.
- `Task` (`:170-193`): `milestone: bool` **before** the defaulted `section_id`, since msgspec
  needs non-default fields first. Put it after `completed_at` (`:181`). `TaskDetail` inherits it.
- `shape.task` (`web/api/shape.py:67-95`): `milestone=bool(row["milestone"])`. All three reads
  get it free: `get_task` → `shape.task_detail` → `tasks.get`, and `list_tasks` / `my_tasks` →
  `shape.task_list` → `tasks.get_many`. Both read `_DETAIL`'s `t.*` (`db/tasks.py:172-179`), so
  no SQL changes for the API.
- Write: add `"milestone"` to `write._EDITABLE` (`api/write.py:61`). `_edits` (`:64-71`) reads
  it off either struct (both need the attribute). `add_task` logs it through `task_edits`
  against the fresh row (`:93-96`), so a create with `milestone: true` writes `created` and
  `milestone false→true` rows, both with `via_api`. `false` writes nothing. `change_task`
  (`:100-121`) needs nothing more.
- Option for the plan: `Subtask` (`:196-201`) + `shape.task_detail` (`:143-149`) could carry
  `milestone` (+2 lines), since R2 draws diamonds on a parent pane's subtask lines. R6 does not
  require it; if adopted, `get_task`'s docstring lists it.

**D7. The MCP** (`web/mcp.py`). The reads return the API structs through `plain`
(`:305-370`, `_detail` `:686-689`), so `milestone` reaches `my_tasks`, `list_tasks` and
`get_task` with no code change. Writes:
- `create_task` (`:493-521`): `milestone: Annotated[bool | None, Field(description="Make it a
  milestone.")] = None`, passed through `_given`. `_given` drops only `None`, so `False` passes,
  which is harmless. Annotation stays `@tool`, which only adds.
- `update_task` (`:524-594`): `milestone: Annotated[bool | None, Field(description="Mark it a
  milestone, or false to make it an ordinary task.")] = None`, passed through `_given`. Do not
  add it to `Clearable` (`:265`). It is already `destructive=True`.
- Docstrings: the field list in `my_tasks` (`:310-312`) gains "milestone (true or false)", and
  `get_task` / `list_tasks` inherit it through "what my_tasks gives". The content list in
  `update_task` (`:569`) gains "whether it is a milestone".
- `INSTRUCTIONS` (`:75-112`): one line in "The model" ("A task can be a milestone, a gate that
  ends a stretch of work; its work is what it is blocked by"), and "whether it is a milestone"
  in the content list (`:94`). `task-dependencies` already edits this text, so write it against
  that.

## Tests

**Existing tests forced to change: none found by reading.**
- `tests/test_mcp.py:29-46`: `TOOLS` is the tool-name set, and no tool is added.
- `tests/test_api.py`: no full-shape pins. Its `== {…}` asserts are on errors and on `fields`
  (`:351`).
- `tests/test_field_tools.py:793` asserts phrases in `update_task`'s schema, not its parameter
  list.
- The route walk (`tests/test_editing.py:841-884`) is per route, and no route is added.
- `tests/golden/rows/*.html` and `rights.json` don't change for a column that no fixture task
  sets. Template diamonds are another brief's concern.

**New tests R1/R5/R6 need:**
1. As Bo on `w.stray`, `{"milestone": "1"}` *alone* to `POST /t/{id}`, and `{"milestone": true}`
   to `PATCH /api/v1/tasks/{id}`: both 403 with the same text, and `snapshot(db)` is unchanged.
   This is D2's guard, in the style of `test_spike_step_11` (`:152-189`).
2. Mark and unmark from the web, the API and the MCP: one `milestone` row each, with the right
   `via_api`, booleans in `before`/`after`, and nothing written for a repeat.
3. The history lines from D4.
4. `get_task`, `list_tasks` and `my_tasks` (API and MCP) carry `milestone`.
5. `create_task` / `POST …/tasks` with `milestone: true` writes `created` and `milestone` rows.
6. `PATCH {"milestone": null}` and the web `milestone=yes` are both 400.

## Docs (exact places)

- `docs/api.md:46` (content list): add "whether it is a milestone".
- `docs/api.md:105-106` (task shape): add `milestone` after `completed_at`.
- `docs/api.md:296-297` (Writing): `POST` takes `milestone`, `PATCH` too. `null` is refused, as
  for `completed`.
- `docs/mcp.md:65-66`: add `milestone?` to the `create_task` / `update_task` rows.
- `docs/mcp.md:126-127` (Rights, content list): add "whether it is a milestone".

## Risks

- **D2's hole** (high if missed): fix it by construction, and pin it with test 1.
- **Log form drift** (`0 → true`), if D3's coercion is skipped: the history still reads right,
  because `_describe` tests truthiness, but the log becomes inconsistent.
- **Merge friction:** `task-dependencies` edits `INSTRUCTIONS`, the `get_task` docstring,
  `TaskDetail` and `_describe`. `list-region-refresh` rewrites the end of `update_task`. Write
  against both branches, not `main`.
