# 02 — Out-of-band updates for subtask rows (R4, R10)

## Answers first

- **Today a subtask's row copy is never sent in a project list.** Every "is the row on the page"
  gate is `parent_id is None or mine` (`routes/tasks.py:302`, `:760`; `routes/attachments.py:129`),
  trash removes only top-level rows (`tasks.py:392`), and add only redraws a top-level parent
  (`tasks.py:495`). The parent's count is redrawn from one origin only: the pane's subtask line
  (`tasks.py:312`).
- **A missing oob target is harmless but noisy.** htmx 2.0.11 drops the piece, logs
  `console.error`, and fires `htmx:oobErrorNoTarget` and `htmx:error` on `body`. `cairn.js`
  listens to neither (only `htmx:responseError`, `cairn.js:265-274`), so nothing reaches the user,
  and the smoke's `pageerror` hook (`tests/browser/step10.py:231`) does not see `console.error`.
  Today's code already relies on this (a pane edit of a task whose row isn't drawn).
- **The row's oob `outerHTML` swap touches only `#task-N`** (htmx `Pe`: insert before the target,
  then remove the target). A sibling `.task-kids` inside `.task-branch` survives. The working design
  holds for redrawing a row.
- **Recommendation:** one shared helper computes the oob pieces for any task change ("around N").
  Every handler renders them through one include. Gate each piece on what is drawn, using the
  viewer's `expanded` set from the store (one read, which `row_context` makes anyway for chevrons).
  Redraw the parent's whole branch only when its live count crosses 0.

## 1. Today's mechanics

Origins (`from`): `row` (`task_row.html:18`, plus `p` from `.list`'s `hx-vals`,
`projects/list.html:51`); `pane` (`task_detail.html:19`: `p` = `back.id`, `mine`); `subtask`
(`subtask.html:2`, inside the pane, so it also carries the pane's `p` and `mine`). The checkbox
replaces `target` with `outerHTML` (`check.html:11`): `closest .task-row` (`task_row.html:20`) or
`closest .subtask` (`subtask.html:3`). "The pane shows T" means `HX-Current-URL` is `/t/T`
(`_pane_shows`, `tasks.py:186`).

| Event × origin | Main piece | Oob pieces (gate) |
|---|---|---|
| complete · row | `#task-N` row (`tasks.py:280`) | pane's done button and title (`_pane_shows(N)`, `:313`) |
| complete · pane | pane's done button | `#task-N` (`parent_id is None or mine`, `:302,:311`) |
| complete · subtask | `#subtask-N` li | parent's `#task-P` (unconditional, `:312`) |
| rename · row | none (`hx-swap="none"`) | pane's title and done button (`_pane_shows(N)`) |
| rename · pane | none | `#task-N` (as above); `assignee_note`, `team_field` (`changed.html:12`) |
| add · pane (`add_subtask`) | li, appended to `#subtasks-P` (`task_detail.html:122`) | `#task-P` (`parent["parent_id"] is None`, `:495`) |
| trash · pane | pane (`#pane` innerHTML) | `delete` `#task-N` (`remove_row = parent_id is None`, `:392`; `task_detail.html:135`) |
| restore (trash) · pane | pane | none (`:404`) |
| history restore · pane | pane | `#task-N` (`parent_id is None or mine`, `:760`) |
| add/remove home · pane | pane | `#task-N` (`mine`); `delete` `#task-N` (remove, `p` = that project, `:592`) |
| attachment · pane | attachments block | `#task-N` (`parent_id is None or mine`, `attachments.py:129`) |
| field value · row or pane | picker or nothing | `#fv-row-N-F` (`from=row`, or the field is a column of `p`), `#fv-pane-N-F` (`from=pane` or `_pane_shows(N)`) (`fields.py:429-434`) |

`row_context` (`tasks.py:330`) keeps `p` only when it is a visible home of the task. A subtask
carries its parent's homes, so `p` holds for subtasks too.

## 2. htmx 2.0.11 (`static/js/htmx.min.js`, `version:"2.0.11"`)

- **No target:** `Te` removes the oob element, then calls `ue(body, "htmx:oobErrorNoTarget")`,
  which logs `console.error` and triggers `htmx:error`. An error is raised only when **no**
  element matches.
- **Styles:** `true` means `outerHTML` on `#<own id>`. `<style>:<selector>` accepts `outerHTML`,
  `innerHTML`, `beforeend`, `afterbegin`, `beforebegin`, `afterend` and `delete`. For any style
  other than `outerHTML`, the oob element's **children** are inserted and the wrapper is dropped
  (`if(!Oe(s,e)){t=p(n)}`, then `c()` moves `n.childNodes`). So
  `<div hx-swap-oob="beforeend:#kids-P">{branch}</div>` appends the branch itself.
- **Selector lists work:** the selector is split on commas (`m()`), so
  `<div hx-swap-oob="delete:#branch-N,#task-N">` deletes whichever exist. It raises no error
  while one matches, in both the project list (wrapped) and My Tasks (bare rows).
- **`allowNestedOobSwaps: true`:** every `[hx-swap-oob]` descendant in the answer is swapped too.
  The branch template **must include `task_row.html` with `oob=False`**. Today `task_row.html:16`
  reads `oob` from context, and `{% with oob=True %}` around a branch would mark every nested
  row. Nested marked rows would then swap twice, or land in the DOM still carrying the attribute.

## 3. Gaps and the smallest change

**Today's gaps for subtasks:** completing or renaming in N's pane never redraws `#task-N` (`:302`)
or the parent's count. Trash and history restore leave the parent's count stale. A change from a
row never updates `#subtask-N` in an open parent pane. `remove_row` (top-level only) would also
orphan `#kids-N`, because it deletes `#task-N` and not the branch. Add from a nested pane
(`:495`) skips the parent row.

**One helper, one include.** Add `_around(conn, request, data, task, event)` in
`routes/tasks.py`. It returns the pieces below. Move `task_detail.html:135-136` and
`changed.html:7-8` into a shared `tasks/oob.html`, included by `changed.html` and at the foot of
`task_detail.html`.

- **drawn(T):** T has a row in the list beside the answer. Rules: `mine`, or (`p` kept and T is
  top-level), or (`p` kept and every ancestor of T is in `expanded`). One small recursive walk up
  the ancestors. Without it, the only cost is console noise: a grandparent can be collapsed while
  the parent stays in the set. Show completed can't be known for an oob piece, so a hidden,
  completed ancestor also leaves only noise.
- **`oob_row` N:** sent when `from != row` and drawn(N). This replaces both `in_list` tests
  (`:302`, `:760`, `attachments.py:129`).
- **`oob_parent_row` P:** sent when N has a parent, drawn(P), and the event changes P's count:
  complete or reopen (every origin, not only `subtask`), add, trash, restore, or a history restore
  of `completed` (it is restorable, `db/activity.py:28`). Rename needs no P row.
- **`oob_parent_branch` P (outerHTML `#branch-P`) instead of the row:** sent when P's live count
  went 0→1 (first add) or 1→0 (last trash). The chevron appears or disappears, and `.task-kids`
  and the add row must appear or go. At a crossing the subtree is only the new subtask or nothing,
  so no walk is needed. It draws kids only if `P in expanded` (a stale expanded id draws as
  collapsed while the count is 0).
- **`oob_kid` (`beforeend:#kids-P`, S's branch):** sent on add when `from` is the pane, P is
  drawn, `P in expanded`, and the count did not cross. It covers (c): a collapsed P has no
  `#kids-P` and gets no piece.
- **`oob_sub_line` (`#subtask-N` li, `hx-swap-oob="true"`):** sent when `from != subtask`, N has a
  parent, and `_pane_shows(P)`. This covers (e). Add from the list also appends the li with
  `beforeend:#subtasks-P` under the same gate.
- **`oob_pane`:** today's rule (`_pane_shows(N)`).
- **`remove`:** on trash, `delete:#branch-N,#task-N`, now for every N (the subtree goes with the
  branch), plus `oob_parent_row` or `oob_parent_branch` for P. `remove_home`'s delete should use
  the same selector.

**The list's "Add subtask…" row (R10).** Put it after `#kids-N`, not inside it:
`<div class="task-kids"><div id="kids-N">branches</div><form …></div>`. Then `hx-target="#kids-N"
hx-swap="beforeend"` appends before the form, and the `.task-kids` nesting still indents the
form. The form sends `{"from": "branch"}`. `add_subtask` answers `main="branch"` (S's branch,
built with `oob=False`) plus `oob_parent_row` P and `oob_sub_line` (when `_pane_shows(P)`). It
needs no branch redraw: the add row exists only while P has kids. Its own form keeps focus, as
the pane's does (`task_detail.html:123`). Also `KEYS.n` (`cairn.js:85-87`) takes the first
`.add-task input` in the section, which would now be a subtask add row. Scope it to the section's
own form.

**What a redrawn row needs.** `row_context` (`tasks.py:330`) gains `expanded` (the store's list
for (`p`, viewer)) next to list-sort's `ordering.current` / `list_sorted`. Every redraw path
already goes through it: `_pane_after`, `add_subtask`, attachments, fields via `_pane_after`.
The chevron's `aria-expanded` comes from `task.id in expanded and task.subtask_count`. The
subtask row hides its grip by `task.parent_id`, before it asks for project rights. Nothing in a
redrawn row reorders. A rename under a title sort, or a new subtask under any sort, stays in
place until reload, as top-level rows do today under list-sort (it passes the sort only for the
grip). `add_task` must answer with a **branch** (no kids), so the tasks Sortable (dragging
`.task-branch`) and `delete:#branch-N` see a new top-level task like the others.

## 4. Rights: ids each handler must settle (`rights-before-render` § Who settles)

R2's test fails any `can_edit` asked during render for an unsettled key, unless a pane template is
on the stack and `task_row.html` is not. `subtask.html` is on the pane's allow-list, so its
`check.html` passes. A branch or row inside an oob piece does not pass.

| Handler | Settles, in addition to today |
|---|---|
| `_changed` (update, complete) | N; P whenever a P row or branch is drawn (all origins, not only `subtask`); the project when kept |
| `add_subtask` | P (its row, and the add row's `can_edit(P,"task")`); new S (its branch row; S's own add row only if S is expanded, never for a new S); the project |
| `trash_task`, `restore_task` | P (its row or branch); the project when kept |
| `restore_value`, `attachments._answer`, `add_home`, `remove_home` | N (now also for a subtask that is drawn) and P where drawn |
| `fields._value_changed` | unchanged (N) |
| the new expand route, and `project_page` | every drawn subtask id from the walk, plus each expanded parent (add row) |

Check the add row's `can_edit(P, "task")` after `P in expanded and P.subtask_count`, so a
collapsed P never asks for it. A rights test should cover `from=row` on a subtask with the
parent's pane open, and the 0→1 branch redraw.

## 5. Show completed

Confirmed: with "Show completed" off, completing a top-level row from its row returns the row
with `is-done` (`tasks.py:280`; `cairn.css:731`). Nothing deletes it, so it stays drawn as done
until reload. The filter applies only when the list is drawn (`LIST_QUERY`, `db/tasks.py:59`).
Subtasks behave the same under the design, with no special case. The parent's count still moves,
because `subtask_count` and `subtask_done` count completed subtasks (`db/tasks.py:37-40`).
Completing an expanded parent keeps its kids drawn (row-only swap) until reload, which then hides
both (R5). One difference is new: the server can't tell whether completed rows are shown when it
draws kids. The expand route therefore needs the toggle on the request. Recommend adding
`completed` to `.list`'s `hx-vals` (`projects/list.html:51`) beside `p`. The 0↔1 branch redraws
in § 3 never depend on it.
