# PLAN — One touch target per column name in the list's head

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (appetite small, no research).

## 1. Summary

Every named column of the list's head gets the menu an editor's field column has today, built
once in a template macro: its two sorts, the active one ticked, "Clear sort" while it is the
sort, and an editor's field actions under them. Each name is drawn as two buttons, the one that
sorts and one that opens that menu, and `cairn.css` shows exactly one: with a mouse the sort
button (beside an editor's chevron to the same menu), by touch the menu's button alone across
the cell's middle zone. The name-first split of the coarse-pointer block is deleted.

## 2. Design

**Template** (`src/cairn/web/templates/projects/list.html`). The head's per-column markup is
made by two macros, replacing `sort_button` and the inline field menu:

- `names(key, name, title, field)` draws the column's name twice: the `.list__sort` button as
  today (same `hx-post`, label, title and arrow; a field's name in `.list__col-name`), then, for
  an editor's field, the `.list__col-btn` chevron as today, then the new `.list__name` button:
  `popovertarget` the column's menu, `aria-label="{name} column menu"` (the chevron's own
  label), the same title, the name in a `<span>` and the same arrow.
- `column_menu(key, name, field, first, last)` draws the column's `.pop.pop--menu`, id
  `col-title`, `col-due`, `col-assignee` or, for a field, `col-{field id}` as today
  (`menu_id`). Its `.picker` holds "Sort ascending" and "Sort descending", each posting
  `{key}:asc|desc` to `/p/{id}/view` like the view control's items, ticked (`is-on` and the
  `.picker__tick` svg) when it is the list's sort; "Clear sort" (`sort: manual`) while this
  column is the sort; then, for an editor's field column only, a `.picker__foot` with today's
  field actions in today's order and under today's rights (`can_edit(field.id, "field")` for
  Edit field…).

The editor test inside the macros is `can_edit(project.id, "project")`, the same settled answer
the page's `may_change` reads (a block-level `set` isn't visible to a macro). Task name, Due
date and Assignee call both macros like the fields; their menus hold the sorts alone.

**CSS** (`src/cairn/web/static/css/cairn.css`). `.list__name` shares `.list__sort`'s look
(one selector list) and is `display: none` outside the coarse-pointer block. In the
`(pointer: coarse)` block the head's `.list__sort` and `.list__col-btn` are `display: none`,
and `.list__name` is drawn: in a column cell it is a block-level flex box `calc(100% - 36px)`
wide between `18px` margins with no side padding (a number's content at its end), in the task
column `min-width: 44px` as today's sort button; its `::before` ring is 44 px tall and as wide
as the button. The handle's zones and ring are unchanged. The split's flex rules
(`flex: 1 1 44px`, `flex: 0 1000 44px`, `:has(+ .list__col-btn)`) and the always-shown chevron
glyph under touch go: nothing is left for them to size.

**JS** (`src/cairn/web/static/js/cairn.js`, `place`). A column's menu now has two openers
(the chevron and the touch name). `place` anchors the menu to the one drawn
(`getClientRects().length`), not the first in the document. Nothing else in the page changes:
`htmx:beforeRequest` already closes a `.pop--menu` whose item posts, light dismiss and Escape
already close it, and `place` already flips it above and follows scrolling.

### Design fit

- **Seam:** the head's render path in `projects/list.html` and its existing `.pop` column menu;
  the coarse-pointer block that writes the head's touch zones; `place`.
- **Adds:** one rule: each column's name is drawn twice, a sort button and its menu's button,
  and the pointer decides which is shown (CSS, nothing at run time).
- **Cost:** about +35 production lines net (template +30, CSS −2, JS +2), tests, goldens and
  spec apart.
- **Case analyses:** none grown. The head's per-column cases (built-in vs field, editor vs
  viewer) already exist; the menu macro keeps them in one place instead of inline in the loop.
- **Deleted:** the name-first split (three flex rules and the `:has(+ …)` margin rule) and the
  touch rule that showed the chevron's glyph.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | Coarse block: `.list__sort`, `.list__col-btn` not drawn; `.list__name` spans the middle zone with a full-width 44 px ring; handles unchanged. Step 22 `touch` zones. |
| R2 | `.list__name` with `popovertarget` and no `hx-*`; `column_menu`'s sort items; `place` on the drawn opener; label "{name} column menu". `test_each_column_name_opens_its_menu_by_touch`; step 22 `touch` (no POST on the tap, menu under the name). |
| R3 | Sort items post to `/p/{id}/view` as the view control's do (own view, no right, no activity); `htmx:beforeRequest` closes the menu. Step 22 picks "Sort descending" and "Clear sort". |
| R4 | `column_menu`'s `.picker__foot` only for an editor's field column, items and rights as today. Pytest (both viewers), `test_editing`'s "column menu" now the field actions, step 22. |
| R5 | `.list__name` not drawn with a mouse; `.list__sort` and chevron unchanged; the chevron's menu is the same macro (sorts at its top). Step 14's mouse checks, `column-menu-still-opens`, step 19's menu place, the goldens. |
| R6 | Handle markup and its ring untouched; phone rules untouched (`.list__head` hidden). Step 22's touch drag and phone checks. |
| R7 | `tests/browser/widths.py` `touch` check rewritten in place; `split`, `_SPLIT`, `split()`, `near()` removed. |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before and after the design: § 2 (editing), § 8 (the interface), § 9 (tests),
§ Conventions. No high-blast-radius path is touched.

- § 2: a control appears only where the route takes it. The sort items post to the view route,
  which needs no right (list-sort R9); the field actions keep today's `can_edit` tests, so a
  view-only person's menu holds no field action and nothing disabled. Rights are the settled
  answers the page already reads (`can_edit(project.id, "project")`, `can_edit(field.id,
  "field")`); no new read per column.
- § 8: one template for every width; touch targets at least 44 px (the zone is the point of the
  cycle); nothing reachable only by hover. The new opener is a `<button>`.
- § 9: goldens under `tests/golden/rows/` change on purpose and are rewritten with
  `CAIRN_GOLDEN=write`; see the deviation below.
- § Conventions: no spec ids in `src/` or `tests/`; no user doc describes the head's taps
  (README, `docs/` grepped), so no doc changes.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The goldens change in the phase's own commit, not "in a commit of its own" (§ 9). | The foreman's ruling, 2026-12-03: goldens are committed with the change that moves them. | A goldens-only commit leaves the code commit red on `test_row_html.py`. |
| Each column's name is in the markup twice (a sort button and a menu button), one hidden per pointer. | Each button has one job and an honest label, and the pointer switch is two CSS rules; screen readers see only the drawn one. | One button switching role at run time (JS on `pointer: coarse`) needs its label and `popovertarget` rewritten after every morph, or a click intercepted ahead of htmx; an invisible overlay over the name leaves a screen reader announcing "Sort by…" on a control that opens a menu. |

## 4. Rabbit holes (resolved)

- **A second opener for one popover.** `place` took the first `[popovertarget]` in the
  document; with the hidden one first, the menu would open at the window's corner. Fixed by
  anchoring to the drawn opener; step 22 asserts the menu opens under the tapped name.
- **Tests that read the name.** Step 14 (`sorting.py`: `_HEAD`, `_NUMBERS`, the long names'
  cut check, `heads_take_their_own_clicks`) and step 18 (`columns.py`'s head locator and its
  "Task name" x) read `.list__sort`, which is no longer drawn by touch. They read the name as
  drawn instead, and step 14's touch taps now open the menu and pick "Sort ascending". Step 14
  also asserts which kinds of head button are drawn per pointer, so a `.list__name` shown with
  a mouse, or a sort button or chevron shown by touch, fails. `.list__col-name` stays only in
  the sort button, so the smoke's `.list__col-name` lookups (steps 2 and 7) still match one
  element per column.
- **Adversarial pass** (done by the planner, appetite small). Inputs the gate would pass while
  broken, and what now catches each: the touch name also posting a sort (no POST after the
  tap, step 22 and step 14); a sort button or chevron still drawn under the name (step 22's
  drawn list and middle-zone hits, step 14's drawn kinds); a name opening another column's
  menu (step 14 compares the open menu to the name's `popovertarget`; step 22's pick posts
  that column's key); the menu placed off its name (step 22, `_UNDER_NAME`); a wrong tick or
  "Clear sort" on an unsorted column (pytest's exact item lists, step 22's tick); a view-only
  person given field actions (pytest, `test_editing`, step 22); the touch name drawn with a
  mouse (step 14's drawn kinds, every desk run). Probe result on the prototype: every named
  column, editor's and viewer's, reaches its name across 43 px of its 80 px cell's centre line
  and its handles across the other 37 px (`.local/touch-head-one-target/probe.py`).

## 5. Risks & open questions

- WebKit's touch: the smoke's WebKit half runs steps 18–26 with touch taps (`touchscreen.tap`);
  popovers and taps on a `popovertarget` button work there (the view control's menu is tapped
  in step 14 today). Touch drags stay Chromium-only, as today.
- `tests/browser/columns.py` is also changed by `safari-drag-scrolls-back` (its `drag-scrolled`
  check). This cycle changes two other spots (the head locator, lines ~158 and ~249); the merge
  should be clean.

## 6. Verification strategy

Red first: `test_each_column_name_opens_its_menu_by_touch` (no `.list__name` on base) and step
22 (`tests.browser.widths`, `_ZONES` finds no name) and step 14 (`tests.browser.sorting`, the
1024 px touch run finds no name) fail on base; logs under `.local/touch-head-one-target/`.
Green: ruff, the narrowed pytest files, steps 22, 14 and 18 alone on ports 8852–8854, the full
pytest, then the smoke in Chromium and in WebKit, alone under the shared lock.

What no gate sees: how the head looks by touch with an arrow on a narrow column, and the menu
on a real iPad. A checklist item in P1 asks for one screenshot of the 1024 px touch head with
a column's menu open (light and dark) under `.local/touch-head-one-target/shots/`, for the PR.
