# 02 — Client side: the board's drag, redraw and phone layout

Anchors are `src/cairn/web/static/js/cairn.js` (js), `src/cairn/web/static/css/cairn.css` (css)
and `src/cairn/web/templates/` on `feature/board-view` (= `main` for these files).

## 1. Drag today, and what the board adds

- **One Sortable per task list** (js:644–673). `sortables(root)` first destroys every Sortable
  under `.rows, .sections` (js:645), then makes one per `[data-sortable-tasks]` with `DRAG`
  (js:626–632: animation, easing, ghost/chosen/drag classes), `group: taskGroup(rows)`,
  `handle: ".task-row__grip"`. `htmx.onLoad` calls it for every load and swap, morphs included
  (js:676–681), so Sortables are always rebuilt from what was drawn.
- **onEnd** (js:651–659) posts `/t/{id}/move` with `project` (closest `[data-project-id]`),
  `section` (`event.to.dataset.section`, `""` for loose), `above`/`below` (`neighbours`, js:599–606:
  siblings' `data-task-id`). `dropped` (js:608–613) skips a no-op drop and posts by
  `htmx.ajax(..., {source: event.to, swap: "none"})`; the answer is a redraw, landed by
  `land`/`put`. `dropHeld` (js:636–640) lands a redraw held mid-drag unless the drop sent one.
- **Held redraw**: `put` (js:462–470) parks any redraw in `heldRedraw` while `Sortable.dragged`.
- **Lanes**: `taskGroup` (js:619–624) names the group `tasks:<lane token>` (`data-lane`, from
  `Lane.token`, `db/grouping.py:92`), so grouped rows drag only among one value's lanes;
  `data-lane-any` takes any. Template: `components/section.html:54`.
- **Sorted turns drag off by omission**: the server draws no `data-sortable-tasks` while
  `list_sorted` (section.html:54) and no grip (`task_row.html:26,33`). `data-sorted` on `.list`
  (`projects/list.html:80`) is CSS only (css:1413 hides a stray grip). Rights work the same way:
  no grip / no attribute where the person may not.

**(a) Sectioned board: literally the same Sortable.** A column's card container is drawn as
`<div class="board__cards" id="cards-{sid|loose}" data-section="{sid}" data-sortable-tasks
[data-sorted]>` (attribute only for `may_change`, PROJECT), cards its direct children carrying
`data-task-id`. No `data-lane` → group `"tasks"` → all columns join; onEnd posts the same move.
Two additions: `sort: !rows.hasAttribute("data-sorted")` (Sortable's `sort:false` disables
reorder within a list but still lets a card cross into another), and while sorted the drop must
mean "the end of that section's dragged order" (R6). The client can't know the manual order, and
`positions.between(None, None)` is `STEP` (near the top, `db/positions.py:16`), so the post needs
a flag, e.g. `end: "1"` instead of neighbours, which `move_task` (`web/routes/tasks.py:500`) maps
to the existing `tasks.move_to_end` (`db/tasks.py:535`): ~3 server lines (server researcher's call).

**(b) Value board: same loop, a second URL.** The cells' routes: a field value is
`POST /t/{id}/fields/{fid}` with `value` = option/person/team id, `""` clears
(`fields/picker.html:24–61`, `routes/fields.py:444`, rule `TASK`); assignee and owning team are
the pane's selects, `POST /t/{id}` with `assignee_id` / `team_id`, `""` clears
(`task_detail.html:68`, `team_field.html:7`; `require_changes` asks `ASSIGN`,
`routes/tasks.py:423`). `_give_lane_value` (routes/tasks.py:436) already maps a grouping key to
exactly these. So the server draws on each value column what to post, and the client stays
generic: `data-set-path` (`""` or `/fields/{fid}`), `data-set-name` (`assignee_id`, `team_id`,
`value`), `data-set-value` (id or `""` for "No value"). onEnd becomes:

```js
const to = event.to.dataset, id = event.item.dataset.taskId;
const sent = to.setName
  ? event.from !== event.to && dropped(event, `/t/${id}${to.setPath}`, { [to.setName]: to.setValue })
  : dropped(event, `/t/${id}/move`, { project, section: to.section,
      ...(event.to.hasAttribute("data-sorted") ? { end: "1" } : neighbours(event.item, "taskId")) });
```

Value columns always draw `data-sorted` (Q5: no within-column reorder). `taskGroup` gains one
case: a `[data-set-name]` list → `{ name: "board", put: (to) => to.el.hasAttribute("data-drop") }`.

**Rights (R5) as the list expresses them: by what is drawn, from settled answers.** A card the
person may not set draws no grip (as `may_move` does), so it can't start a drag: no `filter` /
`draggable` option needed. A column takes drops only with `data-drop` (value board: the value is
settable — `Lane.settable`, false for an archived option or disabled person; "No value" always) or,
sectioned, only when the whole board is `data-sortable-tasks` (PROJECT is per project). Since a
value board's right is per task (ASSIGN or TASK), never per (task, column), grip-per-card plus
put-per-column covers every case. Destroy selector widens to `.rows, .sections, .board__cards`.

## 2. Touch (Q4)

The list passes no touch options: Sortable 1.15.7 defaults `delay: 0`, `delayOnTouchOnly:
false`, `forceFallback: false`, `supportPointer` on. Sortable drives touch with its own touch
emulation, from the grip only (handle), so vertical swipes elsewhere scroll. The list's grip drags
at 375 px today (`tests/browser/redraw.py:559` `phone_drag`, in a `has_touch`/`is_mobile`
context but driven by mouse events; no real touch-event drag is tested — `safari-and-touch`'s
planned step 23 is where that lands). Grips show at 50% opacity on coarse/phone (css:2336) but are
10×15 px, not 44.

Breakpoints: phone is `max-width: 719.98px` (css:585, 2130, 2364…), JS `listWide =
matchMedia("(min-width: 720px)")` (js:1026); tablet/drawer is 720–1099.98 (css:2119; JS
`wideScreen`, js:861; drawer js:788).

**Recommendation:** the card drags by a grip (`.card__grip`, handle `".task-row__grip,
.card__grip"`), not by the whole card: whole-card handles hijack touch scrolling and would need
`filter`/`delay` tuning. Then "no drag below the phone breakpoint" is one CSS rule,
`@media (max-width: 719.98px) { .card__grip { display: none; } }`: no handle, no drag, live
on rotate, no JS. Tablet touch drag falls out as for the list; give `.card__grip` a 44 px
`::before` ring on `(pointer: coarse)` (the chevron's pattern, css:2355–2362) and
`touch-action: none`.

## 3. Opening a card (R4)

The row itself is the opener: `hx-get="/t/{id}" hx-target="#pane" hx-swap="innerHTML"
hx-push-url` with `hx-trigger="click[!target.closest('input, button, a, .grip, .fcell')]"`
(`task_row.html:28–31`), plus a keyboard link `.task-row__open` (`href` + `hx-get`, inheriting
target/swap/push from the row, task_row.html:103). An editor's title is an input (edits in place),
so the title is not the opener for them. The phone's sheet is the same `#pane` restyled
(css:2147–2160), so no width branch. A card reuses this markup verbatim: the card element carries
the same four `hx-*` attributes and trigger (`input, button, a, .grip`), and its title is the
`<a href hx-get>` (read-only per Q1, focusable, Enter opens). The tick needs
`target="closest .card"` (`components/check.html` takes `target`). `markCurrent` toggles
`is-open` on `.task-row` only (js:305–308): widen to `.task-row, .card` (1 line).

## 4. Redraw parity (R7)

A change answers with `HX-Retarget` + `Cairn-List`/`Cairn-Pane`; `land` (js:449–460) checks the
regions still show what was sent, `put` morphs (`morph:innerHTML`) into `#main` or one region.
The board's page must carry `data-list-url` (it lives inside the same `.project` div,
list.html:44–45, so `shows.view()` js:333 works). Morph keeps nodes, so `#view`'s scroll down and
sideways, the pane, a drag (held), focus and held inputs survive; `beforeNodeMorphed` (js:422–429)
calls `keepWidths` only for `.list:not(.list--mine)` (the board must not be `.list`). `keep()` /
afterSettle (js:492–511) restore the `.task-row` selection, pane handle, My Tasks folds and the
Enter-saved title. **Sideways**: the list's sideways scroller is `#view` itself (`.view
{overflow-y:auto}`, css:229, which makes x auto too; `tests/browser/redraw.py:386–410` asserts
`#view.scrollLeft` kept). The board needs its own scroller (R9: the header must not scroll
away at phone width), so give it a stable id, `<div class="board" id="board">`, and idiomorph keeps
the node and its `scrollLeft`; cards and columns with ids (`card-{id}`, `cards-{sid}`) move as the
list's rows do across sections today. **Keyboard**: `visibleRows`/`selected`/`keep` read
`#view .task-row` only (js:41–48, 494), so on a board j/k/Enter/x/n find nothing and no-op, with
no errors; Tab + Enter on a card's title opens it (Non-goals: no keyboard moves). **Quick-add**:
`[data-quick-add]` (js:800–808) finds no add row and silently does nothing: a dead button. The
board must not draw the `.fab` (list.html:143–147; `{% if may_change and not board %}`).

## 5. CSS

The list is a CSS grid per row (`--cols`, css:639–700) with a pinned task column; on a phone,
rows fold their meta under the title (css:2038–2045, 2364–2384). Nothing there is reusable for
columns except tokens. The board is a new block:

- `.board { display:flex; gap; overflow-x:auto; overscroll-behavior-x:contain; align-items:start }`,
  `.board__col { flex: 0 0 280px; }`, header (value + count, ≥44 px: the lane head's pattern,
  `.lane__value`/`.lane__count`, section.html:45–50), `.board__cards { min-height: 3rem }` so an
  empty column takes a drop; `.card` (surface, radius, hairline, padding, `min-height: 44px`,
  cursor), its meta line and small labelled fields; `is-ghost`/`is-chosen`/`is-dragging` reuse
  (css:904–906).
- Pane at ≥1100 overlaps the view: `.main:has(> .pane:not(:empty)) .board { scroll-padding-right /
  padding-right: var(--pane-now) }` (the list's rule, css:1978–1979).
- Phone: `.board { scroll-snap-type: x mandatory; margin-inline: calc(-1 * var(--s4)); }`,
  `.board__col { flex-basis: calc(100% - 40px); scroll-snap-align: start; }`, grip hidden; the
  page doesn't scroll sideways because only `#board` overflows (assert with
  `tests/browser/subtasks.py:167` `no_sideways`). The switch reuses `.segmented` (44 px on phone,
  css:2315).
- Cost: column headers can't stick to the view's top while `#board` is an x-scroller (it becomes
  a y scroll container too); acceptable for v1, or desktop-only `max-height` + per-column scroll
  later.

**Estimate:** ~70–90 CSS lines in one new section.

## 6. Conflicts

- `held-search-choices` (`fix/held-search-choices`) rewrites js:401–511 (`inUse`/`asking`,
  `beforeNodeMorphed`, `land(xhr, html, from)`, `put`). The board touches js:596–681 (drag block)
  and one line at js:306: **no textual overlap**; `put(redraw, true)` keeps its signature there.
  Semantically cards' `hx-get` are never `inUse` (not popovers, not held inputs).
- `row-meta-order` has no `static/` diff yet (spec only); it targets `.task-row__meta` and the
  phone row rules (css:2038–2045, 2130–2400). `list-header-scrolls-off` edits css:697–715.
  Put the board's CSS in its own section (e.g. after css:906 or before the layout-by-width block at
  css:2026) with its own phone `@media`, not inside the shared phone block: no overlap.

## Recommended minimal design

One Sortable construction for list and board: board columns are `[data-sortable-tasks]` lists
whose attributes, drawn by the server from settled answers, say everything — `data-section`
(move) or `data-set-path/-name/-value` (set value), `data-sorted` (no reorder), `data-drop`
(takes drops), grip-per-card (may drag). JS: `sort:` option, one `taskGroup` case, the onEnd
branch, handle and destroy selectors, `markCurrent` selector — **~15–20 lines changed** in
cairn.js, no new module, no board model. Server: `end=1` on `/t/{id}/move` (~3 lines). CSS:
**~70–90 lines**. Optional shared fix: a refused drop (403) leaves the moved node where dropped
until the next redraw, in the list as on the board; reinserting at `event.from`/`oldIndex` on a
`responseError` is ~5 lines.
