# Research 01 — The list's rows, layout and script (R1, R2, R5, R8; meeting section-groups)

## Answers first

- **Keep the working design: a `.task-branch` wrapper.** It survives every script path with
  three small JS edits (the `n` key and the quick-add FAB skip the "Add subtask…" row; nothing
  else). The flat alternative breaks drag and collapse (see § 3).
- **The chevron gets its own grid column (`--lead-w`), between the grip and the checkbox, on the
  project list only** (`.list:not(.list--mine)`, the scope the CSS already uses at
  `cairn.css:1684-1688`). My Tasks and team rows don't get the cell or the column.
- **Indent is `padding-left` on the row, read from a `--indent` that each nesting level of
  `.task-kids` sets.** The `1fr` title column absorbs the padding, so every column right of the
  title stays aligned with the head. No depth comes from the server.
- **Expanding swaps the whole branch** (`hx-target="closest .task-branch"`, `outerHTML`). The
  chevron carries an `id`, so htmx 2.0.11 gives it focus back after the swap. Out-of-band
  answers never redraw a branch. They redraw `#task-N` rows and append into `#kids-N`.
- **Where the two cycles meet:** the rows loop at `section.html:29`, which section-groups turns
  into its lane loop. That loop must include `components/task_branch.html`.

## 1. How the list is drawn today

- `project_view` → `project_page` → `list_context` (`routes/projects.py:94-111`, `:57-80`): one
  `tasks.for_project` read grouped into `loose` and `groups`. `columns_context` (`:83-91`) then
  fills `values` by task id. Subtask ids must join that call and the page's settled rights.
- `list.html`: the head is two empty spans and then the names (`:54`), the loose block (`:99`),
  the sections (`:101`). `section.html`: `.rows[data-sortable-tasks]` (`:28`) and its only loop,
  `{% for task in rows %}{% include "components/task_row.html" %}` (`:29`). The add-task form
  appends to `#rows-…` (`:32-38`).
- `task_row.html` is the grid. Its children are the grip or an empty span (`:19`, always
  first), the tick (`:20`), the name (`:21-49`), `.task-row__meta` (`display: contents` on wide
  screens, `cairn.css:1708`) and the open link. `data-task-id` is on the row (`:16`). The same
  partial is drawn by `add_task` (`routes/tasks.py:246`) and by the out-of-band copies
  (`tasks/changed.html:7-8`, `task_detail.html:136`, `attachments/changed.html:5`). My Tasks
  (`mine/list.html:49`) and teams (`teams/team.html:38`, `mine=True` at `routes/teams.py:45`)
  draw `mine` rows without `project`.
- list-sort (PLAN § list page): sorts in `list_context`, passes `list_sorted` to redrawn rows,
  keeps an empty grip slot while sorted, and turns the head names into `.list__sort` buttons.
  section-groups: lanes in every section, including the loose block, each with an add row. Drag
  stays within a value, folds move to the store, and subtasks never form groups. Its lane loop
  replaces `section.html:29`.

## 2. The grid, the chevron column and the indent

Today `--cols` is `16px 28px minmax(0,1fr) 156px 112px var(--field-cols,) 28px` on `.list`
(`:640`), read by `.list__head` (`:646`) and `.task-row` (`:704`). **My Tasks and team rows
share it** at desktop width. `.list--mine` overrides it only inside its container query
(`:1438`). So the new column must be declared under `.list:not(.list--mine)`, and the `:1687`
override needs it too. Media queries that re-lay a row: the container ≤ 640 px (`:1686-1689`),
the phone grid (`:1852-1861`: `28px 1fr auto`, explicit `grid-column` for `> :first-child`,
`> .tick`, `__name`, `__meta`), and coarse pointer or phone (`:1964-1979`, 44 px rings via
`::before`). The 720-1099 band only moves the pane (`:1787`) and doesn't touch rows.

**Indent.** `--cols` is computed on `.list`, so it can't see a per-row variable. Don't put the
indent in the template. Put it in the row's own `padding-left`. Grid tracks keep their fixed
widths and `minmax(0,1fr)` shrinks by the padding, so the meta and field columns end exactly
where the head's do. Only the grip, chevron, tick and title shift right. Each `.task-kids` sets
`--indent` from the inherited step and cap. The row substitutes it in its own declaration, so the
cap holds at any depth: a fifth `.task-kids` still matches the four-level rule.

```css
.list:not(.list--mine) {
  --lead-w: 20px; --indent-step: 28px; --indent-cap: 112px;   /* step = lead + gap: a child's chevron sits under its parent's tick */
  --cols: 16px var(--lead-w) 28px minmax(0, 1fr) 156px 112px var(--field-cols,) 28px;
}
@container view (max-width: 640px) {
  .list:not(.list--mine) { --cols: 16px var(--lead-w) 28px minmax(0, 1fr) 104px 84px var(--field-cols,) 28px; }
}
.task-kids { --indent: min(var(--indent-step), var(--indent-cap)); }
.task-kids .task-kids { --indent: min(2 * var(--indent-step), var(--indent-cap)); }
.task-kids .task-kids .task-kids { --indent: min(3 * var(--indent-step), var(--indent-cap)); }
.task-kids .task-kids .task-kids .task-kids { --indent: var(--indent-cap); }
.list:not(.list--mine) .task-row { padding-left: calc(var(--s2) + var(--indent, 0px)); }
.task-row__chev[aria-expanded="true"] svg { transform: rotate(90deg); }   /* styled like .section__toggle */
.task-kids > .add-task {   /* "+" under the kids' ticks */
  padding-left: calc(var(--s2) + var(--indent) + 16px + var(--s2) + var(--lead-w) + var(--s2));
}
.list:not(.list--mine) .section__body > .add-task {   /* the section's own add row, past the new column */
  padding-left: calc(var(--s2) + 16px + var(--s2) + var(--lead-w) + var(--s2));
}
@media (pointer: coarse), (max-width: 719.98px) {
  .list:not(.list--mine) { --lead-w: 44px; }
  .task-row__chev { position: relative; width: 44px; height: 28px; }
  .task-row__chev::before { content: ""; position: absolute; top: 50%; left: 50%;
    width: 44px; height: 44px; transform: translate(-50%, -50%); }
}
@media (max-width: 719.98px) {
  .list:not(.list--mine) { --indent-step: 16px; --indent-cap: 32px; }
  .list:not(.list--mine) .task-row { grid-template-columns: var(--lead-w) 28px minmax(0, 1fr) auto; }
  .list:not(.list--mine) .task-row > .task-row__lead { grid-column: 1; grid-row: 1 / 3; }
  .list:not(.list--mine) .task-row > .tick { grid-column: 2; }
  .list:not(.list--mine) .task-row__name, .list:not(.list--mine) .task-row__meta { grid-column: 3; }
  .list:not(.list--mine) .task-row > :first-child { grid-column: 4; }
  .task-kids > .add-task { padding-left: calc(var(--indent) + var(--lead-w) + var(--s2)); }
}
```

- **Checkbox in line (R1).** Every project-list row draws the lead cell: the chevron button, or
  an empty `<span class="task-row__lead">`. The grip or empty span stays the first child, so
  `> :first-child` keeps meaning the grip. `list.html:54` gains a third empty span.
- **44 × 44 (B18, R8).** The chevron's column is 44 px wide at phone width or coarse pointer, and
  its ring fills it. The tick's ring (`button.tick::before`, `:1975`) reaches 8 px left of the
  28 px tick column, into the gap, so the two rings meet without overlapping. A 20 px column
  with a ring would overlap the tick's ring by about 12 px.
- **375 px with the deepest level.** Phone list width is 343 (375 − 2 × 16). At indent 2
  (32 px), a subtask row (no grip) has 343 − 32 − 44 − 28 − 3 × 8 = **215 px** for the title.
  A top-level editor row has 237 px (289 today). Every track is fixed or `minmax(0, …)` and
  `.list--fields` is `min-width: 0` at phone width (`:1851`), so nothing scrolls sideways.
- **Desktop with fields:** `.list--fields { min-width: calc(580px + …) }` (`:1095`) should gain
  `+ 28px` (lead + gap) to keep today's title floor at indent 0. Deep rows accept less.
- **For the gate:** the lead column costs 28 px on desktop and 52 px on a phone, even in a
  project with no subtasks. Hiding it with `:has()` needs a second set of grid templates, since a
  0-width track still has its gap. I don't recommend it.

## 3. Wrapper vs flat, against `cairn.js`

Branch markup:
`<div class="task-branch" data-task-id="N">` holding the row, then (when expanded)
`<div class="task-kids" id="kids-N">` with child branches and the add-subtask form.

Both models keep j/k (`visibleRows`, `cairn.js:37-39`, walks document order and drops rows
without an `offsetParent`, so DOM order is drawn order and collapsed kids aren't in the DOM).
Both keep `x`, `select` and `markCurrent` (`:79-82`, `:50-59`, `:294-297`, all per
`.task-row`), the row click filter (kids aren't inside the parent row), and section folding.
No CSS selector assumes sibling rows: hairlines are per-row backgrounds, there's no
`.rows > .task-row`, `:first-child` only appears inside a row (`:1859`), and `is-fresh` is per
row. They differ in three places:

| | Wrapper | Flat |
|---|---|---|
| Tasks Sortable (`:410-425`: default `draggable` `>*`, `event.item.dataset.taskId`, `neighbours()` reads siblings) | items are branches, so a parent drags with its kids | kids become drop neighbours (a subtask id posted as `above`/`below`), and a dragged parent leaves its kids behind |
| Collapse | one `outerHTML` target | no single element: needs a JS walk or a section redraw |
| Indent | from nesting | a server depth class on every out-of-band row |

**Recommend the wrapper.** Changes it needs:
1. `n` (`cairn.js:84-90`) and the FAB (`:563-573`) select
   `.add-task:not([data-add-subtask]) input[name=title]`. Without that, the first expanded
   parent's add-subtask row wins, and R10 says the section's row still adds a top-level task.
2. `add_task` (`routes/tasks.py:246`) answers with `task_branch.html`, not a bare row. Otherwise
   a new task's later chevron finds no `closest .task-branch`.
3. Out-of-band rows stay row-only (`#task-N`, as now). `row_context` (`:330`) must also say
   whether the row is expanded, which is one store read, so a redrawn parent keeps
   `aria-expanded` right. A new subtask uses `hx-swap-oob="beforeend:#kids-N"` or the form's
   `hx-swap="beforebegin"` on itself, never a branch redraw.
4. `.task-branch` stays `display: block`, because Sortable needs a box. `.is-ghost` then dims the
   whole branch while dragging, which is right.
5. `onLoad` (`:441-449`) on a swapped branch finds no `[data-sortable-tasks]` and runs
   `markCurrent`, which re-marks `is-open` on the kids. `is-selected` inside the swapped branch is
   lost. That is minor: j/k restart from the open row.

## 4. The chevron

Put it after the grip slot (`task_row.html:19`), inside `{% if not mine and project %}`:

```html
{% if task.subtask_count %}
<button class="task-row__lead task-row__chev" type="button" id="chev-{{ task.id }}"
        aria-expanded="{{ 'true' if is_open else 'false' }}"{% if is_open %} aria-controls="kids-{{ task.id }}"{% endif %}
        aria-label="Subtasks of {{ task.title }}" hx-push-url="false"
        hx-post="…expanded route…" hx-vals='{"task": "{{ task.id }}", "open": "{{ 0 if is_open else 1 }}"}'
        hx-target="closest .task-branch" hx-swap="outerHTML">
  <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5L8 6 4.5 9.5" …/></svg>
</button>
{% else %}<span class="task-row__lead" aria-hidden="true"></span>{% endif %}
```

- **Click filter:** `click[!target.closest('input, button, a, .grip, .fcell')]` skips a
  `<button>`, including a click on its `::before` ring, so the chevron never opens the pane.
- **Inherited attributes:** htmx resolves `hx-push-url` from the closest ancestor, and the row
  has `hx-push-url="/t/N"`. Without `hx-push-url="false"`, expanding would push the task's URL
  (`field_cell.html:7` sets false for the same reason). `hx-vals` merges with the row's
  `{"from":"row"}` and the list's `p`, which is harmless and gives the route its project.
- **Label:** keep it stable and let `aria-expanded` carry the state (the disclosure pattern).
  `aria-controls` appears only while `#kids-N` exists.
- **Focus:** htmx 2.0.11 (`static/js/htmx.min.js`) records `document.activeElement` before a
  swap. After the swap, including out-of-band swaps, if that element left the DOM and had an
  `id`, htmx focuses the new element with that id and restores its selection range. With
  `id="chev-N"`, keyboard focus survives the branch swap.
- **Open edit in a child row:** title inputs have no `id`, so a branch swap drops an edit in
  progress. Only this branch's own chevron swaps it, and clicking the chevron first blurs the
  input. That fires `change`, which saves the title (`hx-trigger="change"`), so nothing is lost.
  The rule that keeps this true: **no out-of-band answer replaces a branch**. A redraw of one
  `#task-N` row clears an edit only in that row, as it does for top-level rows today.
- **Swap the branch rather than only `#kids-N`:** the server draws `aria-expanded`, the
  `aria-controls` and the kids in one answer, with no client state. Descendants that are already
  expanded come back expanded, from the same recursive walk.

## 5. Where the two cycles meet

**`section.html:29`**, the rows loop, which becomes section-groups' lane loop. Section-groups
lands first, so this cycle changes that loop's include to `task_branch.html` (with `kids_of` and
`expanded` in context). For that to stay a one-line change, section-groups must keep:
- its lane containers' direct children as Sortable's items: default `draggable`, or one that
  names no `.task-row`. The drop reads `event.item.dataset.taskId`, and the lane's value and
  section from `event.to`, never from the item's inner row.
- the lane add row's answer drawn through one partial, which this cycle points at the branch.
- each lane's count taken from server data (R3), never from counting `.task-row` in the DOM,
  which would count expanded subtasks.
- its add-row selectors (`n`, FAB) tolerant of `.add-task[data-add-subtask]` inside the rows.
