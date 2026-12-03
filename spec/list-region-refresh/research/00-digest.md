# Research digest — list-region-refresh

Four briefs, one decision each, and the contradictions between them settled here. PLAN.md cites
this file and the briefs; the prototype the morph brief ran is `prototype.patch` (its vendored
`idiomorph-ext.min.js` left out: idiomorph 0.8.0 from unpkg, sha256 `5811b9a7…181e`).

## Decisions

1. **Mechanism A: the answer carries the page** ([04-cost](04-cost.md)). At R7's workload a
   whole-list redraw is ~35 ms and ~750 KB (~30 KB gzipped); mechanism B (the answer names the
   change, the page refetches list and pane) does the same server work and sends the same bytes,
   plus two more requests and round trips. A wins on cost; it is also one answer shape.
2. **One swap into `#main`, not an out-of-band pane** ([01-morph](01-morph.md) §1). htmx 2.0.11
   reads `hx-swap-oob="morph:innerHTML"` as style `morph` with selector `innerHTML`, and an
   out-of-band outer morph that drops the request's own source makes the main swap lose the
   extension and replace `#view` silently. One swap (`HX-Retarget: #main`,
   `HX-Reswap: morph:innerHTML`) of a layout that draws the view, the handle and the pane has
   neither problem. `layouts/fragment.html` stays as it is for navigation.
3. **`Idiomorph.defaults.ignoreActiveValue = true`** (01 §2): without it the server's value
   overwrites typed text and caret in the focused field; with it, focus, text, caret and
   selection survive, also when the focused row is re-sorted. Scroll down and sideways, the
   pane's scroll, open popovers and existing Sortables survive by default.
4. **`hx-sync="#main:queue all"` on `<main>`** (01 §3): closes the race where a pane GET detaches
   the source of a slow write's answer (`htmx:targetError`), and keeps answers in order.
5. **`HX-Push-Url: false` on every redraw** (01 §2, pre-existing): a row's tick and title inherit
   the row's `hx-push-url`, so today ticking a row pushes `/t/<id>`; under a redraw the next change
   would then open that pane.
6. **A drag drops any redraw that lands mid-drag** (01 §2): holding and replaying it on drop
   restores the pre-move order; the move's own answer is a redraw and supersedes it.
7. **The oracle for R1 is two htmx GETs, not a load of `/t/<id>`** ([03-tests](03-tests.md) §1):
   the list URL's view block and the pane URL's pane. A load of `/t/<id>` forces "Show completed"
   for a completed task (against R3) and draws the task's project or My Tasks, not a team's or a
   person's page. htmx GETs are byte-stable; normalise with `test_row_html.normalise` and strip
   the answer-only marks (`is-open`, `is-fresh`, `just-done`).
8. **R5's listener is `console` type `error`, not `pageerror` alone** (01 §3, 03 §3): htmx logs
   every error event with `console.error`, including ones on detached elements. Fail on
   `htmx:(oobErrorNoTarget|partialErrorNoTarget|targetError|swapError|onLoadError)` and
   `Invalid re-target`, never on `responseError` or `sendError` (deliberate refusals, step 10's
   offline check). Also assert `#main > #view` after each step: the silent loss logs nothing.
9. **Deletions ≈ 354 production lines** ([02-inventory](02-inventory.md) §2), including the
   `db/tasks.py` helpers only `_around` calls and `columns_context`, which loses its callers.

## Contradictions resolved

- 02 counts the new code at ~50–55 lines assuming an out-of-band pane; 01's one-swap layout and
  cairn.js work bring it to ~85. Net stays ≈ −270.
- 03 proposes `test_no_answer_sends_a_piece_the_page_doesnt_draw` as a separate test; on the
  head it is vacuous (the only target is `#main`). It lives as one assertion inside R1's walk
  ("every swap target in the answer is drawn"), which fails on base for the five Problem cases.
- 01 says make `recount` (cairn.js l. 455) match `#main`; 02 lists only the lane-any refetch as
  dead. With the move answering the redraw, the server draws every lane's count and drops empty
  lanes, so `recount` goes too.
- 03 suggests the redraw drop `is-open`; 01 shows the morph would strip it until `markCurrent`
  re-applies it after settle. The redraw keeps drawing it (`open_id`), and R1's normaliser strips
  it.
