# 03 — Folds on the server, and drag within and between lanes

Scope: R5, R7, R12 (folding for view-only people), R13 (the lane toggle at phone width), Q1 B,
Q5 A. Read on `main` (63cb502) and the `list-sort` PLAN's § "Extension: view settings".

## 1. Today

- `src/cairn/web/static/js/cairn.js` (~350–450): `FOLDED = "cairn:folded"` holds section ids in
  `localStorage`; `fold(section, closed)` toggles `.is-folded` and the toggle's `aria-expanded`;
  one document click handler on `[data-collapse]` flips it and saves; `htmx.onLoad` re-applies
  folds after every swap, so a folded section draws open and then shuts (a flash).
- Quick-add (~560): focuses the first *visible* `#view .add-task input[name=title]`, else the
  first one, and unfolds that one's section (client only).
- `components/section.html`: `button.section__toggle[data-collapse]` (22 px glyph,
  `aria-controls="body-<sid>"`); the loose block has no header and no `data-section-id`, so it
  never folds. Its `.rows` carries `data-section=""`.
- `static/css/cairn.css` 667–677: `.section.is-folded .section__body { display: none }` and a
  rotated chevron. At `(pointer: coarse), (max-width: 719.98px)` (1964–1975) the toggle gets an
  invisible 44 px `::before` ring. Touch folding is a plain click: nothing needs hover.

## 2. Folds on the server (R5)

**Store.** As `list-sort` planned, no migration: list-state keys `section_folds` (JSON array of
section ids) and `group_folds` (JSON array of `"<section id|none>/<group key>/<value id|none>"`,
e.g. `"12/field:7/34"`, `"none/team/none"`). Neither is in `VIEW_KEYS`, so reset keeps them.

**Drawing (no flash, Invariant 8).** `list_context` already reads `views.effective` once
(`list-sort`); it adds the two arrays as sets, and each lane object it builds carries its own
`fold` token and `folded` flag (computed in Python, so templates stay dumb). `section.html` adds
`is-folded` and `aria-expanded="false"` from `section.id in section_folds`; the lane partial does
the same from `lane.folded`. A direct load and an htmx swap of `#view` both draw the stored
state. The `htmx.onLoad` re-apply loop is deleted. Entries that match nothing drawn (a deleted
section, a lane with no tasks now, another grouping's lanes) are simply not matched.

**Route.** In `routes/views.py` beside `/view` and `/view/reset`:

```text
POST /p/{id}/view/fold
  section = <section id> | ""          ("" = the loose block; matches data-section and add-task)
  lane    = <group key>/<value id|none> (optional; absent = the section itself)
  folded  = 1 | 0
→ 204, no body
```

- `project_or_404` first; no `editing` ask, no activity row (as `/view`).
- `section` not a section of this project → 404 (Invariant 1: ids inside a request). `section=""`
  without `lane` → 400 (the loose block has no section fold). `lane`'s key parsed against the
  project's groupable choices (the grouping parser, 400 with its sentence); value an integer or
  `none`, no existence check: the answer is 204 either way and the entry is only ever matched
  against the person's own list, so nothing leaks.
- Posts the wanted state (`folded=1|0`), not "toggle", so a repeat is idempotent; it sets or
  unsets one entry, never the whole array, so two tabs can't overwrite each other's other folds.

**Write.** One helper shared with `subtask-rows`' `expanded`:

```text
views.mark(conn, project_id, user_id, key, entry, on, live) -> None
  read the person's row for key   -- on the WRITE connection, inside db.write()
  add or remove entry; drop entries whose section isn't in `live`
  upsert (or delete the row when the array is empty)
```

The read must go through the `db.write()` connection, not `db.read`: `BEGIN IMMEDIATE` then
makes the read-modify-write atomic against another tab. `live` is the project's section ids (one
indexed query on `section_project`, cheap enough inside the write), so `section_folds` and
`group_folds` stay bounded by live sections × values. Lane entries whose value has no tasks now
stay (bounded, and the lane comes back folded if the value returns).

**Shared shape with `subtask-rows`.** Its R7 needs a task-visibility check (404), so it is its own
route, but the same module and helper fit: `POST /p/{id}/view/expand` with `task=<id>` and
`expanded=1|0`, `views.mark(…, "expanded", task_id, on, live_task_ids)`. Distinct keys, no
conflict; recommend naming `views.mark` in this cycle's PLAN so cycle 7 reuses it.

**Section id reuse (probed).** `section.id` is `INTEGER PRIMARY KEY` without `AUTOINCREMENT`, and
`sections.delete` hard-deletes, so deleting the newest section and adding one reuses its id
(probed on SQLite 3.54: delete id 2, next insert gets 2). A person who folded the old section sees
the new one folded. Pruning on that person's next write doesn't help in time. Fix: in
`sections.delete`'s write, one statement strips the id from every person's two keys for that
project (probed, works):

```sql
UPDATE view_personal SET value = (
    SELECT json_group_array(j.value) FROM json_each(view_personal.value) j
    WHERE NOT (view_personal.key = 'section_folds' AND j.value = :s)
      AND NOT (view_personal.key = 'group_folds' AND j.value LIKE :s || '/%'))
WHERE project_id = :p AND key IN ('section_folds', 'group_folds');
```

**Client.** `fold(container, closed)` generalises to any `[data-fold]` container (`.section`,
`.lane`); the click handler takes `toggle.closest("[data-fold]")` (a lane toggle finds its lane
before its section), flips the class at once (optimistic), then posts with
`htmx.ajax("POST", "/p/<id>/view/fold", {source: toggle, swap: "none", values})`, like
`dropped()` does, so the CSRF header comes from `<body hx-headers>`. Chain each toggle's post on
the previous one's promise so two quick clicks land in order. A failed post leaves the screen as
clicked; the next load shows the stored state. No `hx-post` attribute on the toggle (see § 3).

**Quick-add.** When it has to open a folded section (and now a folded lane) to reach an add row,
it should post the unfold too (recommend): otherwise the task just added sits in a container
that reloads folded, which reads as "my task vanished".

**`cairn:folded`.** Not read any more (non-goal: not carried over). Recommend one guarded line at
script load, `try { localStorage.removeItem("cairn:folded"); } catch {}`, so the dead key doesn't
linger; it is a no-op once gone.

**Race worth naming.** A fold click followed at once by a `#view` redraw (Show completed) can be
answered before the fold's write commits, and draws it open. Rare, self-correcting on the next
toggle; not worth a lock.

## 3. View-only people (R5, R12) and `tests/test_editing.py`

- The route asks only visibility, so it joins `ALLOWED` under `list-sort`'s reason ("your own view
  of a project"); the walk then skips it. A test should still post it as a view-only person and
  see the fold come back on reload.
- `edit_controls` counts any non-comment `hx-post`; `list-sort` row 5 exempts exactly
  `hx-post="/p/\d+/view(/reset)?"`. Driving the toggle from `cairn.js` with data attributes keeps
  it out of that regex, so no exemption needs widening. (If the plan prefers `hx-post` on the
  button, widen to `(/reset|/fold)?`, still anchored at the quote.)
- Pitfall: `edit_controls` matches `data-sortable` anywhere. The lane's value attribute must not
  start with it (use `data-lane="team:7"`, not `data-sortable-group`), and `data-sortable-tasks`
  stays editor-only as today, or every view-only grouped list fails the test.
- Lane toggles are plain buttons for everyone, as section toggles are today.

## 4. Drag within and between lanes (R7, Q1 B)

**Sortable groups (confirmed in the vendored 1.15.7).** Its group preparer turns a string into
`{name}`; with `pull` and `put` unset, `checkPull` is true and `checkPut` is true only when both
lists' `group.name` are equal. `put` may also be an array of names or a function
`(to, from, dragEl, evt)`. So each lane's `.rows` gets
`group: "tasks:" + rows.dataset.lane` (e.g. `tasks:field:7:34`, `tasks:assignee:none`), and a
drop is possible only into lanes of the same value, in any section or the loose block. Ungrouped
lists keep `"tasks"`. Section dragging is untouched (`draggable: ".section"` over `#sections`).

**DOM ids.** The add-task form targets `#rows-…`; a colon in an id breaks the `#id` selector htmx
uses. Lane ids use only safe tokens: `rows-<sid|loose>-<value id|none>` (one key per list, so the
value is enough). The colon-bearing key lives in `data-lane` only.

**Lane neighbours are enough (verified).** `tasks.move` takes the positions of `above`/`below` in
the target section and writes `positions.between(lo, hi)`: the midpoint, `below - 1` at the top,
`above + 1` at the end. Only the relative order of the dragged lane's tasks matters, and any
position between two lane-neighbours (or past the lane's first or last) keeps it; other lanes'
relative order can't change because only one row moves. A simulation over 20,000 random drops
(one section, three lanes, real `positions.between`) found 0 out of lane order. `crowded()`
renumbers the whole section by position, which preserves everything. Hidden completed rows are
skipped exactly as they are today.

**Validation already in `move_task`.** The section must belong to the project (404); neighbours
are looked up with `section_id IS <target>`, so a neighbour in another section (stale tab) is
ignored, and if both are ignored the task goes to the section's end. Stale edge (as today): one
neighbour live and the other ignored puts it at `lo + 1`, which may pass a lane-mate. Acceptable.

**No server value check (recommend).** The move never writes the value; grouping is personal and
can differ between tabs; a check would need the client to post its grouping and could only refuse
a stale drop that harms nothing (the task still shows in its own value's lane). R7 is a UI
property: the group names plus the browser smoke prove it. `move_task` stays as it is.

**Sorted lists.** No `data-sortable-tasks` while sorted (`list-sort`), so no lane Sortable; unchanged.

**Forward note for `subtask-rows`.** `neighbours()` reads `previousElementSibling`; once subtask
rows sit inside a lane's `.rows` it must skip them, or a subtask (no home here) becomes a
neighbour and the drop falls to the section's end.

## 5. After a drag or an add (R3, list-sort Q5)

- **Emptied source lane:** leave it, with its count 0, until the list redraws (recommend). It keeps
  the drag-back target and its add row; removing it could leave a section with no lane, no add
  row and no drop target until redraw. R1 holds on every render.
- **Counts:** recount client-side, one small `recount(rows)` (direct `.task-row` children) on a
  drop (from and to lanes) and after an add swaps into a lane. No server work, and R3's count is
  right on render anyway. Leaving it stale would show "3" over four rows after an add.

## 6. Phone (R13)

Make the whole lane header one `button.lane__toggle` (value pill or avatar, name, count,
chevron) with `aria-expanded` and `aria-controls`; at `(pointer: coarse), (max-width: 719.98px)`
it is `min-height: 44px` and full width, so the 44 px target is real, not a ring. One line:
flex row, `min-width: 0`, name `overflow: hidden; text-overflow: ellipsis; white-space: nowrap`,
pill/avatar and count `flex: none`. The section header can't do this (an editor's name is an
input), so the section toggle keeps its ring.

## Recommendations

1. `POST /p/{id}/view/fold` (`section`, optional `lane`, `folded=1|0`), 204, `project_or_404`
   only, in `ALLOWED`; set/unset one entry via `views.mark` reading on the write connection.
2. Draw folds from the store in `list_context` and the templates; delete the `onLoad` re-apply;
   remove `cairn:folded` once.
3. Toggle from `cairn.js` (optimistic, chained posts, no `hx-post`); quick-add posts its unfolds.
4. Prune non-live section ids on each write, and strip a deleted section's id from everyone's
   folds in `sections.delete`'s write (id reuse).
5. Sortable group `tasks:<key>:<value|none>` per lane; `data-lane` for the value; `move_task`
   unchanged, no server value check.
6. Leave emptied lanes until redraw; recount lane counts client-side.
7. Lane header is one full-width 44 px button at phone width.

## Open questions

- **Prune a deleted section from every person's folds in `sections.delete`?** It touches other
  people's rows, but only to remove an id that no longer exists. Recommend yes (one statement,
  same write); otherwise accept a rare new section that draws folded.
- **May a task be dropped into an empty section while grouped?** It has no lanes (Q2), so with
  per-value groups nothing can land there, and a task can never reach a section where its value
  has no lane except by ungrouping. Recommend: the empty section's `.rows` accepts any `tasks:`
  group (`put` function); the value doesn't change, so Q1 B holds, and the lane appears on
  redraw. A non-empty section without that value's lane stays unreachable by drag (state it in
  the PLAN as accepted).
- **Does quick-add's unfold persist?** Recommend yes (§ 2).
- **Send the group key with `lane`, or take it from the person's current grouping?** Recommend
  sending it: explicit, validated, and a stale tab can't fold the wrong grouping's lane.
- **Name clash:** `list_context` already calls its section pairs `groups`; recommend renaming
  that to `sections_rows` (or similar) in this cycle so "group" means a lane only.
