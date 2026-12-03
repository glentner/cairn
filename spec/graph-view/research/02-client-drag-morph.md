# Research 02 — The client: morph, CSP, the drag seam, pointer events, opening a node, CSS

Anchors are at `origin/main` 37280ac unless marked *board* (the board worktree's PLAN, or its
uncommitted P1 `src/`, where the shared drop code has **not** landed yet). Probes ran in a
throwaway static lab (the vendored htmx and idiomorph copied in, `python3 -m http.server`),
driven by Playwright 1.65.2 in headless Chromium and WebKit; Firefox wasn't installed.

## 1. Redraw and morph

- Vendored: htmx **2.0.11**, idiomorph **0.8.0** with its htmx extension in one file, SortableJS
  1.15.7 (`src/cairn/web/assets.py:32-34`); `<body hx-ext="morph">` (`templates/base.html:21`).
- A redraw lands through `land` → `put` (`cairn.js:449-470`) as `htmx.swap(…, "morph:innerHTML")`
  into `#main`, `#view` or `#pane`. Idiomorph callbacks keep held fields, `<details open>` and a
  popover's style (`cairn.js:420-431`); none touch SVG.
- **Probe (Chromium and WebKit, same results):** an SVG morphed from 2000 to 2400 px wide.
  Every element stayed in the SVG namespace, a node added by the morph included. `transform`,
  `d`, `stroke-dasharray`, `viewBox`, `width`, `class`, `data-*`, `aria-label` and `<text>`
  content all updated. `transform.baseVal` and `getTotalLength()` read the new geometry. Nodes
  and arrows matched by `id` kept their identity (an expando survived), and an id-less removed
  node went. The scrolling wrapper `div` (with an `id`) **kept `scrollLeft` = 500**. A
  `foreignObject` holding HTML morphed cleanly too: the inner `div` stayed XHTML and its text
  updated.
- htmx processes `hx-get` on a node the morph added: clicking it filled `#pane`.

## 2. CSP

App pages send **no CSP**: no header and no `<meta>`. The only CSP is on attachment downloads
(`routes/attachments.py:507`). Templates already use inline `style=` (`projects/list.html:81`).
So nothing forbids `style=` or `<style>` in SVG. Still: **use classes for colour and
presentation attributes for geometry**. The theme tokens are `light-dark()` custom properties
(`cairn.css:23-60`), and `var()` works in a stylesheet's `fill`/`stroke`, not reliably in a
presentation attribute. Probed: `.node circle { fill: var(--accent) }` resolves to each
scheme's value in light and in dark (Chromium, WebKit).

## 3. The drag seam

- **Today:** `sortables(root)` (`cairn.js:644-675`) builds Sortable on `[data-sortable-tasks]`
  and `[data-sortable-sections]`. Each `onEnd` calls `dropped(event, url, values)`
  (`cairn.js:608-613`), which returns `null` for a no-op or `htmx.ajax("POST", …, {source:
  event.to, swap: "none"})`, then `dropHeld(sent)` (`cairn.js:636-640`).
- **Held redraws:** `put` holds a redraw while **`Sortable.dragged`** is set (`cairn.js:463`) and
  stores it in `heldRedraw`. `dropHeld` lands it at the drop unless the drop sent something.
  `Sortable.dragged` is Sortable's own static, so a pointer drag can't set it. **Add one flag:**
  `let pointerDrag = null;` and `const dragging = () => Boolean(Sortable.dragged || pointerDrag);`,
  with `put` testing `dragging()`. The graph sets `pointerDrag` once its movement passes the
  threshold (§4), clears it at the drop, then calls `dropHeld(sent)` exactly as `onEnd` does.
- **Board PLAN (§ Drag, amendment 2):** drop lists carry `data-drop-path` (a suffix after
  `/t/{id}`) and `data-drop-values` (JSON). `onEnd` posts them. A refused answer puts the item
  back at `event.from`/`event.oldIndex`. Not in the board's `src/` yet: its `cairn.js` diff is
  one line (`markCurrent` gains `.card`).
- **Smallest shared signature** (proposed to the board, or added by this cycle on rebase):

  ```js
  // Post a drop where the server drew it (`data-drop-path`, `data-drop-values` on `target`),
  // plus what the drag adds; on a refused or failed answer, `putBack()`. Returns what it sent.
  function drop(item, target, extra, putBack)
  //   url    = `/t/${item.dataset.taskId}${target.dataset.dropPath}`
  //   values = { ...JSON.parse(target.dataset.dropValues || "{}"), ...extra }
  //   item.addEventListener("htmx:afterRequest", (e) => { if (!e.detail.successful) putBack(); }, { once: true })
  //   return htmx.ajax("POST", url, { source: item, swap: "none", values })
  ```

  Sortable passes `(event.item, event.to, neighbours?, () => reinsert at from/oldIndex)`. The
  graph passes `(node, svg or tray, { due_date }, () => node.setAttribute("transform", before))`.
  Refusal comes from `htmx:afterRequest`, not the promise: htmx.ajax's promise resolves at once
  for a change waiting its turn (`cairn.js:1066-1068`). `htmx:responseError` already toasts the
  403's reason (`cairn.js:275-285`).
- **Probe:** `htmx.ajax` with an SVG `<g>` as source inherited `hx-headers` (the CSRF token)
  from `<body>`, posted `due_date=…` to `/t/1`, and a refused answer (501 in the lab) fired
  `htmx:afterRequest` with `successful: false`, where `putBack` restored the transform.
- **Graph's markup:** `<svg … data-drop-path="">` (the pane's own route, `POST /t/{id}`). The
  client adds `{due_date}`. The tray carries `data-drop-values='{"due_date": ""}'`. Note that
  `dataset.dropPath === ""` is falsy: the board's "takes a drop only if it carries
  `data-drop-path`" must test `hasAttribute`, not truthiness.

## 4. Pointer events on SVG

- `setPointerCapture` on a `<g>` works (`hasPointerCapture` true). **Probe:** after capture, every
  `pointermove` targets the `g` even with the pointer 30 px off the node. `pointerup` and
  `lostpointercapture` arrive in the same task: Chromium 185.6 then 185.7 ms, WebKit both at
  49 ms. Promptly, in both.
- **Capture only past a threshold (about 4 px).** Probed: capture at `pointerdown` retargets the
  ensuing `click` to the `g`, so a plain click never reaches the `<a hx-get>` and the pane
  doesn't open. With the threshold, a still click targets the `circle` inside the `<a>` and
  opens the pane. A real drag's `click` lands on the `g`. Swallow it in a capture-phase `click`
  listener (`preventDefault` + `stopPropagation` while a drag just ended). Probed: the pane
  stays shut.
- **clientX → SVG x:** for an unscaled SVG (`width` attr == viewBox width), `clientX −
  svg.getBoundingClientRect().left` equals `getScreenCTM().inverse()` (both 100 with the canvas
  scrolled 30 px). Use the rect; it already reflects the scroll.
- **Snap:** have the server draw `data-x0` (day 0's x), `data-px-per-day` and `data-day0`
  (ISO) on the `<svg>`, `data-due` on each node, and the tray's right edge (`data-tray-w`).
  `days = Math.round((x − x0) / ppd)`, and the node's transform snaps to `x0 + days·ppd`. The
  would-be date is `day0 + days` in **UTC** arithmetic (`Date.UTC`, `toISOString().slice(0,10)`;
  label via `Intl.DateTimeFormat(…, {timeZone: "UTC"})`), so DST never shifts a day. Show it in
  a `<text class="graph__when">` the node draws, empty when still. A drop on `data-due`'s day
  sends nothing. Escape mid-drag should cancel and put the node back before the Esc handler
  closes the pane (`cairn.js:17-28`).
- **touch-action (probe, Chromium touch via CDP):** `touch-action` on a `<g>` is **ignored**:
  `pan-y` or `none` there still gave `pointercancel` after two moves. On the `<svg>` (or the
  wrapper), `pan-y` or `none` gave seven moves and a `pointerup`. Putting it on the `<svg>`
  costs tablets their one-finger sideways scroll over the whole canvas.

## 5. Opening a node

- htmx 2.0.11's `shouldCancel` uses `t.closest("a")` and `r.href` (truthy `SVGAnimatedString`),
  so it **cancels an SVG `<a>`'s navigation** too. **Probe (Chromium, WebKit):** a click on an
  SVG `<a href hx-get hx-target="#pane">` filled the pane with no navigation. Focus then Enter
  did the same. `tabIndex` is 0 on the `<a>` and −1 on the `<g>`.
- **Tab:** Chromium tabbed `#before` → node-1's `a` → node-2's `a` → `#after`. WebKit's
  headless Tab skipped every control, HTML buttons included: that's macOS's default
  keyboard-navigation setting, the same as the list's own links. Per MDN, SVG `<a>` with
  `href` is focusable and activates on Enter, and SVG `tabindex` is supported, in Firefox and
  Safari as well
  (developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/a,
  …/Reference/Attribute/tabindex); not probed here.
- `cairn.js`'s Enter shortcut stands aside for `a` (`cairn.js:106`), and `closest("…, a, …")`
  matches an SVG `a` (probed).
- **Markup:**

  ```html
  <g id="node-{id}" class="graph__node" data-task-id="{id}" data-due="…"
     [data-drag] transform="…">
    <a href="/t/{id}" hx-get="/t/{id}" hx-target="#pane" hx-swap="innerHTML"
       hx-push-url="/t/{id}" aria-label="…">
      … <rect class="graph__hit" …/>
    </a>
  </g>
  ```

  The hit rect is 44 px tall on coarse pointers, `fill: transparent`, not `none`, which takes no
  pointer events. Draw the focus ring as a class on a child (`a:focus-visible .graph__ring`),
  not `outline`. Add `.graph__node` to `markCurrent`'s `.task-row, .card` (board `cairn.js:306`)
  for `is-open`.

## 6. CSS

- `.view` scrolls down only (`cairn.css:229-234`). The board's `.board` (board `cairn.css`, new
  section) is `display:flex; overflow-x:auto; overscroll-behavior-x:contain` with negative
  margins to the view's edges, plus the pane-room rule at ≥ 1100 px. The graph's wrapper takes
  the same recipe, holding one `<svg>` of fixed `width`, and needs a **stable `id`**
  (`#graph`), which is what kept `scrollLeft` across the morph.
- **Below 720 px**, CSS alone: `@media (max-width: 719.98px)` hides the wrapper and the switch's
  Graph button (give it a class, since the switch's buttons are distinguished only by `hx-vals`
  in board `view_control.html`) and shows the note. Use the inverse at ≥ 720 px. Same breakpoint
  as `listWide` (`cairn.js:1026`). `display:none` also takes the nodes out of the tab order.
- **Opening with today in view:** set `scrollLeft` from a server-drawn `data-today-x` once per
  wrapper element (mark it with an expando). The morph keeps the element, so a redraw never
  re-centres it.

## Recommendations for PLAN

1. Morph as is: no idiomorph callback for SVG. The wrapper gets `id="graph"`, and every node,
   arrow and rule a stable `id`.
2. One shared `drop(item, target, extra, putBack)` and one `dragging()` predicate in `put`. The
   graph adds a pointer drag (~60 lines) that calls them, plus `dropHeld`.
3. Capture past a ~4 px threshold; swallow the click a drag ends with; Escape cancels.
4. The server draws `data-x0`, `data-px-per-day`, `data-day0`, `data-tray-w`, `data-today-x` and
   `data-drop-path=""` on the `<svg>`, `data-drop-values` on the tray, and `data-due` and
   `data-drag` (only with `Action.TASK`) on nodes.
5. Opener: SVG `<a href hx-get>` per node, colours by class from the existing tokens.
6. Touch: v1 drags on `pointerType` mouse or pen only, with `touch-action` untouched, so tablets
   keep sideways scroll and change dates in the pane. Touch drag would need
   `touch-action: pan-y pinch-zoom` on the `<svg>`. That's a ruling for the foreman.

## Risks

- The board's shared drop code isn't written yet. Its signature may differ, and the graph
  rebases onto whatever lands. Truthiness of `data-drop-path=""` is a trap (§3).
- A `once` `htmx:afterRequest` listener on the node can catch another request's answer if two
  drops of one node are in flight. Changes take turns (`cairn.js:353-386`), so it's unlikely.
- WebKit Tab order depends on a macOS setting. Firefox behaviour was cited from MDN, not probed.
- Hidden-but-drawn SVG on phones costs bytes (Q13's bench measures it).
