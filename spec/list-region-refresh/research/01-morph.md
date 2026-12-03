# Research 01: the morph merge (idiomorph in htmx 2.0.11)

Prototype: `$TMPDIR/lrr-prototype` (a detached worktree at 9ad684e, changes left uncommitted). It
holds the vendored file, the script tag, `hx-ext` on `<body>`, and `_redraw()` in
`routes/tasks.py`, which answers `update_task`, `complete_task` and `trash_task` with
`views.current_list`. Probes, seed and server restart script are in `probe/`. Measured in
Playwright's Chromium 159 headless shell, at 1280×700, with 1a, 1c and 2 repeated at 375×740. The
list was the symposium fixture plus 60 rows. A second person's view of the list is sorted by title.

## 1. What to vendor, and how it is declared

- **File:** `idiomorph-ext.min.js` from **idiomorph 0.8.0** (the npm latest, published
  2026-09-05). It is 11,037 bytes (about 3.9 KB gzipped) and holds the core and the `morph`
  extension; sha256 `5811b9a7…181e`. Source:
  `https://unpkg.com/idiomorph@0.8.0/dist/idiomorph-ext.min.js`. The licence is **0BSD
  (Zero-Clause BSD)**, not BSD-3. README l. 90, which names the vendored licences, gains it.
- **Works with htmx 2.0.11.** The extension uses `defineExtension`/`handleSwap`, and every probe
  swapped through it.
- **Declaration:** `hx-ext="morph"` on `<body>`. htmx finds extensions by walking up from an
  element. For the main swap it walks from the **requesting element** (`swapWithStyle(…,
  contextElement)`, htmx.js l. 1794–1830). For an out-of-band swap it walks from the oob target
  (l. 1496). `HX-Reswap: morph:innerHTML` goes through the extension (probe headers confirmed).
- **An out-of-band `morph:innerHTML` is impossible.** `oobSwap` splits the value at the first
  colon (l. 1466–1473), so the style becomes `morph` and the selector `innerHTML`. The probe logged
  `htmx:oobErrorNoTarget, innerHTML`. Only `hx-swap-oob="morph"` (an outer morph) works, and only
  if the fragment draws `<aside class="pane" id="pane" aria-label="Task detail">` exactly as
  `app.html` does.
- **An out-of-band pane morph can destroy the list.** htmx runs oob swaps before the main swap.
  Suppose the pane's morph removes the request's own source (a pane control the redraw drops, or
  a pane now showing another task). The main swap then finds no extension, because a detached
  element has no `<body>` above it. It falls back to `defaultSwapStyle`, which is `outerHTML`, so
  `#view` is replaced by its own contents. The probe (`probe/detach.py`) saw this, and nothing
  reached the console.

  The same case survives one swap: `HX-Retarget: #main` with `morph:innerHTML`, answered by a
  layout that draws `#view`, the handle and `#pane` (prototype `layouts/redraw.html`, run with
  `PROTO_MAIN=1`). The extension is looked up once, before the morph starts.
- **Replaying a held answer** with `htmx.swap()` must pass `{contextElement: document.body}`.
  Without it, `getExtensions(undefined)` finds nothing and the swap falls back to `outerHTML`.

## 2. What a morph keeps

Each row below is a redraw that arrived while the state was in place. The answer came from
`htmx.ajax` ticking another row, so focus did not move.

| State | Idiomorph defaults | With `Idiomorph.defaults.ignoreActiveValue = true` |
|---|---|---|
| Focus in a row's title `<input>` | same node, still focused | same |
| Its typed text and caret | **overwritten with the server's value**, caret at the end | kept (text, caret at 5) |
| Pane title `<textarea>`: focus, text, selection | focus kept; text and selection **lost** | all kept (selection 3–7) |
| Focused row re-sorted (index 12 → 0) | focus and caret kept, also with `moveBefore` deleted (as in browsers without it): idiomorph moves the other rows around the active one | same |
| `.view` scrolled down 400 and sideways 120; pane scrolled 250 | kept | kept |
| A row field's picker popover, open | stays open (same node by id) | same |

Other client state in `#view`, read from `cairn.js`:

- **`htmx.onLoad` re-runs** for each top-level node the morph returns: 2 per redraw with `#view`
  plus the oob pane, 3 with `#main`. `Sortable.create` ran **0 times**, because `sortables()`
  skips lists where `Sortable.get` already finds one. Every list kept its instance.
  `markCurrent` and `markComment` re-run, which is harmless.
- **`.is-selected`** (j/k, l. 50–59) **is lost.** Idiomorph syncs `class` to the server's value.
- **`.is-open`** is drawn by the server and re-applied by `markCurrent` after settle. It is kept.
- **Folds** (`is-folded`, `aria-expanded`) are drawn by the server from the stored view. They were
  kept in the probe only because of timing. The hold at l. 414–419 waits only for requests whose
  `target.id === "view"`. A tick, a title or the pane targets its row, itself or `#pane`. A redraw
  rendered before the fold POST lands therefore draws the section open, and it stays open until
  the next redraw.
- **`is-fresh`** appears only if the server marks the added task's row. A later redraw drops the
  class without any visible effect. Not probed.
- **Handlers keyed on `#view`** stop firing under `HX-Retarget: #main`: l. 161 (closes the
  dialog), l. 416 (the fold hold) and l. 455 (`recount`).
- **A drag in progress** (`Sortable.dragged` set) survives a redraw. The drag continues, the move
  posts, and the final order equals a reload's. While it lasts, the class sync strips
  `is-ghost`/`is-chosen`, and the placeholder jumps back to the server's order until the next
  dragover.

  Holding the answer and replaying it on drop is **wrong**: the replay restored the order from
  before the move (the page and a reload disagreed). The correct hold drops any redraw that lands
  mid-drag. The move's own answer, a redraw under R1, supersedes it. Replay only if the drag
  ended without a move.
- **R4's "focus follows"** does not come free. Enter in a row title blurs it (`data-enter-blurs`,
  l. 8–11), so focus is on `<body>` when the redraw lands. Focus held during the request does
  follow the moved row (see the table).
- **Pre-existing, now visible.** The row's `hx-push-url="/t/<id>"` is inherited by its tick and
  its title input. Ticking a row, or committing its title, pushes `/t/<id>`, on the base too
  (`probe/dbg3.py`, `PROTO_OFF=1`). Under a redraw, the next change sends that URL as
  `HX-Current-URL` and opens that task's pane. `HX-Push-Url: false` on the redraw cancels it
  (htmx l. 4721–4731).

## 3. Errors, and how a smoke sees them

- htmx `console.error`s **every** error event (`triggerEvent` → `logError`, l. 3166). That
  includes errors raised on detached elements, whose events never reach a `document` listener.
  The smoke should listen with `page.on("console")`, keeping `type == "error"` lines that match
  `htmx:(oobErrorNoTarget|targetError|swapError|onLoadError)` or `Invalid re-target`, and with
  `page.on("pageerror")`. `htmx:responseError` is logged too, and steps that are refused on
  purpose (400/403 toasts) raise it, so exclude it.
- **The race:** a pane title committed by clicking another row, with the POST slowed 600 ms
  (`probe/race.py`). The pane's GET lands first and detaches the textarea. The answer then logs
  `htmx:targetError, #view` and `Invalid re-target`, because `resolveRetarget` searches from the
  source's own root (l. 4839), and the rename never reaches the list.

  With `hx-sync="#main:queue all"` on `<main>` there is no error: the rename shows, then the pane
  opens. Queuing also stops a stale answer from landing after a newer one. A queued request whose
  element is gone is simply not sent (l. 4335).
- The silent `#view` loss in §1 logs nothing, so the smoke should also assert `#main > #view`
  after each step.
- `globalViewTransitions` is on. Every morph ran inside a view transition with no visible
  problem.

## Implications for PLAN

1. **Vendor** `src/cairn/web/static/js/idiomorph-ext.min.js` (0.8.0, 0BSD). In `assets.py` add
   `IDIOMORPH = "/static/js/idiomorph-ext.min.js?v=0.8.0"` and put it in `SHELL`. In `base.html`,
   add `<script src="{{ assets.IDIOMORPH }}" defer>` after htmx and `hx-ext="morph"` on `<body>`.
   Add the licence to README l. 90.
2. **One swap, not oob.** One helper sets `HX-Retarget: #main`, `HX-Reswap: morph:innerHTML` and
   `HX-Push-Url: false`. It renders the page with a redraw layout (view section, handle, pane).
   Move `app.html`'s `<main>` contents into an include shared by both layouts (about 10 lines).
   `fragment.html` stays as it is for navigation. This avoids the colon limit and the silent
   `#view` loss.
3. **Add `hx-sync="#main:queue all"` on `<main>`** in `app.html`. It closes the detached-source
   race and out-of-order answers. Pane GETs wait behind a slow write.
4. **`cairn.js`, about 25 lines:**
   - `Idiomorph.defaults.ignoreActiveValue = true` (1 line).
   - Keep the selected task's id and re-apply `.is-selected` after settle (~4).
   - Widen the fold hold (l. 416) to requests from inside `#main` (1).
   - Make l. 161 and l. 455 match `#main` (2).
   - Drag: in `htmx:beforeSwap`, skip and stash while `Sortable.dragged`. Replay in `onEnd` only
     when no move was posted, via `htmx.swap("#main", html, {swapStyle: "morph:innerHTML"},
     {contextElement: document.body})` (~10).
   - R4: Enter in a row title remembers the input; after settle, if it is still connected,
     refocus and `scrollIntoView` (~5).
5. **What can't be kept, and the simplest fix:**
   - Client-only classes (`is-selected`, Sortable's) are re-applied rather than preserved.
   - Under `ignoreActiveValue`, a focused field's `defaultValue` stays at its pre-commit value, so
     a later refusal reset (l. 281) restores the old title. This is minor; accept it or refresh
     `defaultValue` on `htmx:afterRequest`.
   - Browsers without `moveBefore` were emulated, not run. Run the smoke in WebKit once if it is
     cheap.
6. **Smoke (R5):** add the console filter and the `#main > #view` assertion from §3, and a
   slow-POST case (a pane title committed by opening another row).
