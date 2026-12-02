# 02 — The list under grouping, and the lane's add-task row

Scope: R3 (drawing), R6, R8, R12, R13, R14. Anchors are on the base (63cb502) unless a branch is
named. `list-sort` and `team-field` are plans, not code; `rights-before-render` is built (P2,
e401c3a).

## 1. Rendering today, and the lane structure

- `list_context` (`src/cairn/web/routes/projects.py:57-80`) splits `tasks.for_project` rows by
  `section_id` and returns `loose` and `groups` (`:70`, `:74`), where **`groups` means sections**;
  `is_empty` reads it (`:76`). It is read by `list.html:101`, `section.html:31` (`not groups`: the
  loose add row shows only while there are no sections) and, on the rights branch, by
  `project_page`'s `settle` line. **Rename it to `sections`** in all four places (the Python local
  needs another name: `cairn.db.sections` is imported). HTML doesn't change; goldens hold.
- `section.html`: header with the fold toggle (`:11`, `data-collapse`, no `hx-post`), `.rows`
  `#rows-<sid|loose>` with `data-section` (`:28`), add form posting `title` and `section`, target
  `#rows-…`, `beforeend` (`:31-38`). `task_row.html:13` asks only `can_edit(project.id, "project")`
  for the grip.
- **Proposed shape.** `list_context` gives each section (and the loose block) `lanes`: `None`
  ungrouped, else an ordered list of `Lane(slot, fold_key, value_id, label, look, rows, folded, settable)`
  from one shared split function (the API's R10 needs the same order). `section.html` keeps
  today's body verbatim when `lanes is none`; otherwise:

```jinja
{% for lane in lanes %}
<div class="lane{% if lane.folded %} is-folded{% endif %}" data-fold="{{ lane.fold_key }}">
  <h3 class="lane__head">
    <button class="lane__toggle" type="button" data-collapse aria-expanded="{{ 'false' if lane.folded else 'true' }}"
            aria-controls="lane-{{ sid or 'loose' }}-{{ lane.slot }}">
      <svg class="lane__chev" …></svg>
      <span class="lane__value">{# pill, person chip, or "No value" #}</span>
      <span class="section__count lane__count">{{ lane.rows | length }}</span>
    </button>
  </h3>
  <div class="lane__body" id="lane-{{ sid or 'loose' }}-{{ lane.slot }}">
    <div class="rows" id="rows-{{ sid or 'loose' }}-{{ lane.slot }}" data-section="{{ sid }}" …>rows</div>
    {% if may_change and lane.settable and (section or not sections) %}{# add form, § 3 #}{% endif %}
  </div>
</div>
{% endfor %}
{% if not lanes and may_change and (section or not sections) %}{# today's plain add row (Q2) #}{% endif %}
```

  `slot` is the value id or `none`; the key is fixed per page, so ids are unique. The heading
  wrapping a button is the accordion pattern; a button can't contain a heading.
- **Drawing values (R3).** A single-select option: `<span class="pill {{ colour | colour }}">`
  (`field_value.html:19`); `colour` gives `c-<name>`, which sets `--tint`
  (`cairn.css:103-114`). The owning team: the same pill (`task_row.html:53`); team-field's PLAN
  draws a team value the same way from `Value.team = {id, name, colour}`. A person:
  **`person_chip.html` can be reused as it is**, with `actions=[]`, `short=False` and a
  `{display_name, colour}` mapping (the row's `assignee_name`/`assignee_colour`, or
  `Value.person`); `teams/team.html:23` already passes `actions=[]`. **`team_field.html` can't be
  reused**: it is the pane's owning-team `<select>` and asks `can_edit(detail.id, "assign")`
  (`:4`), a key nobody settles. Pills go in a small `components/lane_value.html`, not copied
  inline.

## 2. Counts

`LIST_QUERY` takes `parent_id IS NULL` (`src/cairn/db/tasks.py:49-62`), so a lane's rows are the
top-level tasks, completed ones included while "Show completed" is on. The count is
`lane.rows | length`, drawn in the header, so it shows while folded. There's no section count on
the project list today (My Tasks and team pages have `.section__count`, `mine/list.html:45`).
Adding one isn't required and would rewrite every project-list golden, so don't.

## 3. The lane's add row (R6)

- Today `add_task` (`routes/tasks.py:220-252`) asks `PROJECT` on the reader (`:226`), checks the
  section, then in one write calls `tasks.create` and `created()` (`:372-374`, one `created` row).
- **Precedent:** `api/write.py:65-85` already asks `editing.require` on the writer inside
  `db.write()`, creates the task, then sets `assignee_id`/`team_id` with
  `activity.task_edits(…, tasks.update(…))`. `_set_values` (`:145-158`) asks `TASK` on the writer
  and logs `field:<id>` rows. `db.write()` (`db/__init__.py:97-111`) runs `ROLLBACK` on any
  exception, so a `PermissionDeniedException` from `require` inside the write leaves no task.
  The writer uses `sqlite3.Row` and sees its own uncommitted rows, and P2's set query uses
  `json_each` (no temp table), so `can_edit` works there.
- **Form.** Hidden `section`, `group` (the view token: `assignee`, `team`, `field:<id>`) and
  `value` (the id). The "No value" lane and the ungrouped form send no `group`, so the ungrouped
  HTML doesn't change. `hx-target="#rows-<sid|loose>-<slot>"`. The aria-label names the section
  and the value.
- **Route.** Before the write: parse `group` against the project's groupable columns with the
  function the view route uses. Anything not groupable gets a 400 with R11's sentence, built
  from the request's text only (§ Invariants 1). An empty `value` sets nothing. Inside the write,
  after `create` and `created`:
  - for `assignee` or `team`: `require_changes(conn, me, task_id, {name: value})`
    (`tasks.py:359-369` asks `ASSIGN` with its `what`), then `activity.task_edits(conn, who,
    before, tasks.update(conn, task_id, {name: value}))`. `tasks.clean` refuses a disabled person
    or a missing team (`db/tasks.py:331-353`);
  - for `field:<id>`: `editing.require(conn, me, task_id, Action.TASK, VALUES)`, then
    `fields.set_value` (which checks the option's field and archive state, and the person's
    status: `db/fields.py:499-505`, `:533-540`), logged as `routes/fields.py:_logged` logs it
    (`:410-413`), before `None`.

  The history then shows "created" plus one line for the value. `tasks.Invalid` goes to
  `_refuse` (400) and a refusal is a 403, both rolled back.
- **The fragment** stays `task_row.html` with `fresh=True`. A row doesn't depend on its lane
  (list-sort already passes `list_sorted`), so `add_task` needs no grouping. Its golden
  (`add-task.uma.html`) is unchanged.
- **Empty section:** `lanes == []`, so one plain add row (Q2). **The loose block** keeps
  `section or not sections`.

## 4. Redrawn rows

Every swap path keeps the row where it is, and none can break a lane:
- `_changed` swaps the main row in place, and `tasks/changed.html:7-8` sends `#task-N` out of band;
- add/remove home, restore and attachments send the out-of-band `#task-N` row;
- a value edit sends only `#fv-row-N-F` (`fields/changed.html:4`);
- trash deletes `#task-N` (`task_detail.html:135`).

A task sits in exactly one lane (R1), so `#task-N` stays unique. Counts and an emptied lane go
stale until the list redraws (list-sort's Q5).

## 5. The view control (R8, R9)

list-sort's `view_control.html` isn't built yet; this section follows its PLAN.
- **Label:** `{sort label}` alone, or `{sort label} · Grouped by {name}`. A field keeps its name;
  the built-ins read in lower case mid-label ("Grouped by owning team").
- **Menu:** a "Group by" block for every viewer listing R2's choices, with `is-on` on the
  current one. Each item `hx-post`s `{"group": …}` to `/p/{id}/view`, which list-sort's anchored
  exemption (`hx-post="/p/\d+/view(/reset)?"`) already covers. "Make this the project's view"
  posts `sort` and `group`; it stays an edit control and stays in the walk. "Reset" shows while
  `View.own ∩ VIEW_KEYS` isn't empty.
- **Stale grouping (R9):** the resolver returns none, so the label names no grouping and "None"
  is marked.
- **`test_editing.py`:** add `"group": "assignee"` to the walk's `form`. The fold route joins
  `ALLOWED` (`:694-706`) as "your own view of a project".

## 6. View-only (R12) and the fold toggle

`edit_controls` (`tests/test_editing.py:107-124`) counts any non-comment `hx-post`, `<input`,
`class="grip`, `data-sortable` and `class="add-task`. Lane headers hold a `<button>`, a pill or a
person chip with no actions, which it doesn't count. **Recommend the fold toggle carry no
`hx-post`.** `cairn.js` folds at once, as today (`:362-379`), then posts with `htmx.ajax` (the
same way as `dropped`, `:396`, which carries CSRF), using the URL built from `.project`'s
`data-project-id` and the key from `data-section-id` or `data-fold`. With that:
- `edit_controls` needs no new exemption;
- unfolded ungrouped sections keep their markup, byte for byte.

If the build uses `hx-post` instead, widen the anchor to `(/reset|/fold)?`. JS changes either way:
- `toggle.closest(".section")` (`:371`) must become `.closest(".lane, .section")`, or a lane
  toggle folds its whole section;
- `n` (`:84-91`) should look for the add row in `.closest(".lane, .section")`;
- quick-add (`:561-572`) must also open a folded lane, on that page only.

## 7. Phone (R13)

- **Today:** `.section__toggle` is 22 px (`cairn.css:667`) and reaches 44 px only through an
  invisible `::before` ring (`:1964-1977`), which `getBoundingClientRect` doesn't measure.
  `.pill` ellipsizes poorly as `inline-flex`, so the codebase falls back to
  `display: inline-block` (`:1439`, `:1688`). `.person-chip__name` already truncates (`:949`).
  At phone width the list sets `min-width: 0` (`:1851`).
- **Proposed:**
  - `.lane__toggle { display: flex; align-items: center; gap: var(--s2); width: 100%;
    min-width: 0; white-space: nowrap }`, at `min-height: 44px` under `(pointer: coarse),
    (max-width: 719.98px)` (about 32 px otherwise);
  - `.lane__value { min-width: 0; overflow: hidden }`;
  - `.lane__value .pill { display: inline-block; max-width: 100% }`;
  - `.lane__count, .lane__chev { flex: none }`;
  - `.lane.is-folded .lane__body { display: none }`, with the chevron rotated as in `:676`.

  The whole header is the target, so a smoke can measure it.

## 8. R14

The measure (`refactor/rights-before-render:tests/test_row_rights.py`, around lines 224-246)
traces every connection and counts statements with `cairn/db/editing.py` on the stack. It renders
once unmeasured, then requires equal rights and total counts at 2 rows and at 40. A second test
(`:281`) fails any `can_edit` key a row template asks for that the handler didn't settle.
- **Lanes ask nothing.** Headers draw from the rows and values, and `may_change` is the settled
  `project` answer (`list.html:14`).
- **`settable` costs no ask.** It is `may_change` combined, in Python, with a per-key statement
  of B19 (a project editor who adds a task may also `ASSIGN` and `TASK` on it) and the value's
  validity (an archived option or a disabled person can't be set). Validity is one read per
  page: option order, which R4 needs anyway, and the disabled people.
- **Tests:** add a grouped case to both tests, and assert grouped rights count equals the
  ungrouped count at the same N.

## 9. Goldens

- **Ungrouped, nothing folded, toggles without `hx-post`:** no section or row markup changes.
- **On purpose:** the control's menu gains "Group by" in `project-list.{ada,oz,tom}`,
  `project-list-full.tom` and `task-full.tom` (on top of list-sort's rewrite). Rewrite them with
  `CAIRN_GOLDEN=write` and say that the diff is confined to the popover.
- **New cases:** grouped list for an editor and for a view-only person.
- **Unchanged:** the row fragments and `mine.*`/`team.*` stay as they are if My Tasks' toggles
  are left alone, and `rights.json` stays as it is.

## Recommendations

1. Rename `groups` → `sections`. Lanes are `None` when ungrouped, and that path renders today's
   body verbatim.
2. Lane header: an `h3` holding one full-width fold button with the chevron, the value
   (`lane_value.html`, `person_chip.html` with no actions) and a `.section__count`.
3. Lane add row: hidden `group` and `value`. Parse before the write. Inside the write ask `ASSIGN`
   or `TASK` on the new task and log `created` plus the value; a refusal rolls back.
4. Fold toggles post from JS, not `hx-post`.
5. Add grouped cases to the R14 tests and the goldens.

## Open questions

- **Q-a: where does "may set on a new task" live?** Recommended: a small function in
  `src/cairn/db/editing.py` (a human-gated path), pinned by a test that `can_edit` on a freshly
  created task agrees with it for every person in the matrix. The R6 split test monkeypatches
  both. Alternative: `may_change` alone, with the in-write check as the backstop; but if B19
  splits, the page would then show a control the route refuses (§ Invariants 2).
- **Q-b: what does the lane for an archived option or a disabled person show?** Recommended: no
  add row there; nobody can set that value. Treat it as "may not set" under R6.
- **Q-c: should a count follow an add?** Recommended: `cairn.js` recounts a lane's `.task-row`s
  after a swap into it or a drop. That needs no server read; otherwise counts update on redraw.
- **Q-d: where do quick-add and `n` add under grouping?** Recommended: the first visible add row,
  as today. Its lane header names the value it will set.
