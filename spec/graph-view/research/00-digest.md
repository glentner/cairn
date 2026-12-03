# Research digest — graph-view

Three read-only briefs (2026-12-03), at `origin/main` 37280ac and the board's signed-off design
(`spec/board-view/` at 063c267, on `feature/board-view`), plus the planner's prototype
([`prototype.patch`](prototype.patch), a detached worktree at the GOAL commit 8bfa489).

- [`01-server-seam.md`](01-server-seam.md): `list_context`, the arrows' read, rights, the
  statement and parity harnesses, the bench, the smoke.
- [`02-client-drag-morph.md`](02-client-drag-morph.md): the morph on SVG, CSP, the shared drop,
  pointer events, opening a node, CSS.
- [`03-geometry.md`](03-geometry.md): the pure module: scale, packing, titles, arrows, scale proof.

## Decisions

1. **One context, three renderings.** The board's bool `board` becomes `drawn_as`, one of
   `views.LAYOUTS` (`"list" | "board" | "graph"`), from `views.layout(view)`; the board's
   `board_lanes` becomes `value_lanes`, computed for the board and the graph. `list.html`'s one
   branch gains an `elif`. The graph skips the subtask walk as the board does, and settles exactly
   what the list settles (01 §1, §4).
2. **The arrows come from the blocked-count read, not a read of their own.** A separate
   `between()` read is one statement, but a list with no field columns and no open row spends 11
   at 20 and 200 rows and the graph would spend 12: R8 fails by one (01 §2). `_BLOCKERS` becomes
   ungrouped, `(task_id, blocker_id, done)`, `blockers()` counts in Python, and `Blockers` gains
   `ids`. The arrows are the drawn tasks' blocker ids that are also drawn: exactly R4 and Q10, with
   the blocked mark still counting every visible blocker. **Prototype:** with the folded read,
   the 86 tests of `test_dependencies`, `test_dependency_marks`, `test_dependency_pane`,
   `test_milestone_counts`, `test_milestone_rows`, `test_milestones`, `test_rights_spent` and
   `test_redraw` pass unchanged. `project_page` reads the settled answers through a small public
   reader in `web/http.py`, which is a high-blast-radius path: a deviation row (PLAN § 3).
   *Superseded at the adversarial review:* the route calls the existing `blockers` template
   global with `{"request": request}`, so `http.py` is untouched and the row is gone (PLAN § 4a,
   finding 17).
3. **The geometry is `cairn.web.timeline`,** pure (no connection, no request, no markup), beside
   `web/filters.py`. `layout(lanes, items, edges, today) -> Graph`, frozen dataclasses; it drops
   edges with an end not drawn, duplicates and self-edges, so "each arrow once" is its own
   guarantee (03). **Prototype:** 300 tasks, 150 edges: `layout` in 0.90 ms (median of 20), a
   canvas of 1,392 × 3,556 px, and a plain printer's SVG of 118,280 B raw / 11,976 B gzipped
   (the list's page: 739,258 / 29,073). Its seeded property tests (no overlap, snap round trip,
   each arrow once, lateness exact, deterministic, the scale table) pass.
4. **The snap: a day is a column, a node sits at its centre** (03, over 02's edge snap). The
   server draws `data-x0`, `data-ppd` and `data-day0` on the `<svg>`; the client's day is
   `day0 + floor((x − x0) / ppd)` in UTC arithmetic, and `x < x0` is the tray. `day(x(d)) == d`
   exactly, so the drag and the server agree on every day.
5. **The row pitch is 44 px,** so R9's 44 px target on a coarse pointer holds by construction:
   the server can't tell the pointer, and a taller hit area on a 32 px row would overlap its
   neighbour (03 Risks, resolved here). The cost is height: about 3,500 px at 300 tasks on twelve
   weeks.
6. **The morph handles SVG as it is.** htmx 2.0.11 with idiomorph 0.8.0 keeps elements in the SVG
   namespace, updates `transform`, `d` and `viewBox`, matches by `id`, and keeps a scrolling
   wrapper's `scrollLeft` when the wrapper has a stable `id` (02 §1, probed in Chromium and
   WebKit). No idiomorph callback. Every node, arrow and rule gets a stable `id`.
7. **One shared drop.** `drop(item, target, extra, putBack)` posts `/t/{id}` plus the target's
   `data-drop-path` with its `data-drop-values` and the drag's `extra`, and puts the item back on
   a refused answer (`htmx:afterRequest`, `successful: false`). The board's `onEnd` and the
   graph's pointer drag both call it; `put()` holds a redraw while `dragging()`, which reads
   `Sortable.dragged || pointerDrag` (02 §3). The graph's `<svg>` draws `data-drop-path=""`, so the
   board's "carries a drop path" test must be `hasAttribute`, not truthiness.
8. **The pointer drag** captures only past ~4 px (a still click must reach the node's `<a>` and
   open the pane), swallows the click a drag ends with, and Escape cancels it (02 §4, probed).
9. **Opening a node:** an SVG `<a href hx-get hx-target="#pane" hx-push-url>` per node; htmx
   cancels its navigation; Tab and Enter work in Chromium (02 §5, probed).
10. **Colours by class** from the theme's `light-dark()` tokens; geometry by presentation
    attribute. App pages send no CSP (02 §2).
11. **Below 720 px, CSS alone** hides the wrapper and the switch's Graph button and shows the
    note (02 §6).
12. **Tests join existing harnesses:** `test_group_view.py:651` and `test_row_rights.py`'s
    `PAGES` (2 vs 40 rows), `test_redraw.py`'s 20/200 test and its parity walk, with a guard
    skipping row-only changes; plus an explicit graph-total ≤ list-total check (01 §5). The bench
    grows dates and dependencies on both trees (01 §6). Smoke step 25 on port 8805,
    `tests/browser/graph.py` (01 §7).

## Contradictions resolved

- **Snap at the column's edge (02) or centre (03):** centre, with floor (decision 4).
- **Row pitch 32 or 44 (03 left it open):** 44 (decision 5).
- **A separate arrows read (01's fallback) or the folded read (01's recommendation):** folded
  (decision 2); the separate read fails R8.

## Questions raised (questions checkpoint)

- **Touch drag on tablets** (02 §4, Recommendations 6). Chromium honours `touch-action` only on
  the `<svg>` or its wrapper, not on a node, so a touch drag of a node costs tablets their
  one-finger sideways scroll of the whole canvas. Recommended: the drag answers mouse and pen
  only, and touch changes the date in the pane, as the board's ruling did for phones (`board-view`
  Q4). R6 reads "they SHALL be able to drag its node", with no pointer named, so this narrows it:
  it is a question for the sign-off (PLAN § 5, Q-T), not a deviation row. The adversarial review
  added option (C), a hold before a touch drag, which keeps one-finger scrolling and R6 as
  worded; PLAN § 5 now recommends it.

No question blocks the design.
