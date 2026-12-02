# Research 02 — the client shell the palette plugs into

Paths are under `src/cairn/web/` unless they start `tests/` or `spec/`. JS = `static/js/cairn.js`,
CSS = `static/css/cairn.css`.

## 1. Keys

- **`KEYS` (JS:75–101).** One `keydown` listener on `document`, bubble phase. It returns when the key
  isn't in `KEYS`, when `event.defaultPrevented`, or on any `metaKey`/`ctrlKey`/`altKey` (JS:96);
  then when `typing(event.target)` (focus in `input, textarea, select, [contenteditable]`, JS:33)
  or **any** `dialog[open]` or `.pop:popover-open` exists (JS:97); and Enter on a
  `button, a, summary, [role=checkbox]` stays native (JS:98).
- **Esc chain (JS:6–25).** In a field: `blur()` and return. It doesn't `preventDefault`, so a modal
  dialog's native cancel still fires and the dialog closes on the same press. Otherwise any
  `dialog[open]` → return (the dialog closes itself natively); an open `.pop` → return; else the
  pane's `[data-close-pane]` is clicked, or the j/k selection is cleared.
- **The drawer's keys run first (JS:499–520, capture phase).** While the drawer is open, Esc closes
  it with `stopImmediatePropagation`, and Tab is **trapped to `#sidebar` links**: a focus outside the
  sidebar is pulled back to its first item. A palette opened over an open drawer would lose Tab, so
  opening it must call `closeDrawer({ refocus: false })` (JS:481) first.
- **What a Cmd/Ctrl+K handler needs:**
  (a) Listen on `document`, in the **capture** phase, before the `typing()` checks. Match
  `event.key.toLowerCase() === "k"` with `metaKey` on Apple platforms and `ctrlKey` elsewhere. On
  macOS, Ctrl+K in a text field is "delete to end of line", so don't take it there. Then call
  `preventDefault()`: in Chromium and Firefox, Ctrl+K focuses the browser's own search box. KEYS
  already ignores chords (JS:96).
  (b) Return without opening when `document.querySelector("dialog[open]:not(#palette)")` exists.
  `#dialog` and `#confirm` are the two dialogs (`layouts/app.html:30–39`).
  (c) Yes, a `<dialog>` shown with `showModal()` is enough. While it's open, JS:97 stands KEYS down,
  and its box is focused, so `typing()` stands it down twice over. The palette's own
  Enter/Up/Down handler must live on the palette.
  (d) Nothing in the shell returns focus from a dialog in general. `#dialog` and `#confirm` rely on
  native `showModal`/`close`, which put focus back on the element that had it. The only explicit
  focus return is the drawer's (`closeDrawer` refocuses `[data-open-drawer]`, JS:487). R1 asks for
  focus back "to the element that had it", so save `document.activeElement` on open and
  `focus({ preventScroll: true })` it on `close`. Don't rely on the native restore alone: the
  focused element may have been a field that the Esc chain (JS:16) blurred first.
- **Existing dialog helpers.** `htmx:afterSwap` shows `#dialog` when a form lands in it and closes it
  when `#view` is redrawn (JS:148–157). A click on the backdrop or on `[data-close-dialog]` closes
  `#dialog` (JS:165–170). `#confirm` gets its own `showModal` (JS:175–190). None of these looks at
  any other dialog.

## 2. Navigation

- **No `hx-boost`.** Links carry `hx-get` + `hx-target` + `hx-push-url`. In the sidebar that's
  `hx-target="#view" hx-swap="innerHTML show:#view:top" hx-push-url="true"`, inherited from
  `.sidebar__links` (`components/sidebar.html:19`). Task rows use
  `hx-get=open_url hx-target="#pane" hx-swap="innerHTML" hx-push-url=open_url`
  (`components/task_row.html:18`). htmx config (`base.html:9`): `historyCacheSize: 0`,
  `refreshOnHistoryMiss: true`, `globalViewTransitions: true`, and `outerHTML` as the default swap.
- **`/t/<id>` (`routes/tasks.py:201–228`).** An htmx GET answers `components/task_detail.html` alone,
  **whatever the target**. `is_htmx` is false for a history-restore request (`http.py:78`). A direct
  load renders My Tasks with `?mine=1`, or else the task's project (`back`, the first visible home
  when there's no `p`), with the pane open (`open_id`). Targeting `#view` would put the pane inside
  the view: wrong. Task and comment results target `#pane`.
- **`/p/<id>`, `/teams/<id>`.** Through `page()` (`http.py:84`): the view block alone for htmx, the
  whole shell on a direct load. These target `#view` with `innerHTML show:#view:top`, as the sidebar
  does.
- **Recommended way to open a result.** `htmx.ajax("GET", url, { target, swap, push: url })`. htmx
  2.0.11 passes `push` through (`htmx.min.js`, `ajax` → `push:r.push`; history reads
  `t.etc.push||hx-push-url`). It pushes in `beforeSwapCallback`, so `location` is already the new
  URL by the time of `htmx:afterSwap` and `htmx:afterSettle`. Avoid `location.assign`: it reloads the
  whole page, which no other link in Cairn does. A task opened from a page with no list, such as
  Settings, puts the pane over that page; the probe confirmed it works. Team pages already do this
  (`?mine=1`). Its close button then goes to `/p/<back>`, or to `#view [data-list-url]` when the
  page has one (JS:304–310).
- **Back.** The history cache holds nothing (size 0), so on `popstate` htmx misses and calls
  `location.reload(true)`. **Back is a full direct load of the earlier URL.** The probe confirmed it
  at both widths: a `window` marker was gone, and the pane was empty on `/settings`. The pane
  "restores" only as the server renders that URL. `htmx:historyRestore` (JS:556) never fires in
  practice.

## 3. The comment anchor (R10)

- **Rendering.** Comments render eagerly, in the pane template (`components/task_detail.html:129` →
  `task_comments.html` → `comment.html:3`, `<li class="comment" id="comment-<id>">`), from
  `pane_context` (`routes/tasks.py:103`). Nothing is lazy. An add, edit or delete redraws
  `#comments-<task>`, and an edit swaps `#comment-<id>`. Any class put on a comment is lost then.
- **The scroll container is `.pane` at every width.** It's `overflow-y: auto` (CSS:241–251): absolute
  over `.main` on wide (CSS:1701), a sheet on medium (CSS:1834), and a fixed full-screen sheet on
  the phone (CSS:1858–1869). On the phone, `.detail__bar` is **sticky** at the top of the sheet,
  about 61 px tall (CSS:1870).
- **htmx scrolls to the anchor itself.** `issueAjaxRequest` splits the path on `#`. After settle,
  `if(m.anchor){ querySelector("#"+anchor).scrollIntoView({block:"start"}) }` runs. A missing
  element is skipped silently, so a deleted comment gives no error. The pushed URL keeps the
  fragment: with `push:"true"`, htmx appends `#anchor`, and a string with `#` is kept as it is.
- **Probe** (throwaway Cairn, Playwright Chromium, a task with 32 comments, the 16th targeted):

  | case | URL after | comment top / pane top | `:target` |
  |---|---|---|---|
  | wide, `htmx.ajax` with `push: url` or `push: "true"` | `/t/1#comment-19` | 0 / 0 | no |
  | wide, direct load | same | 0 / 0 (the browser's own scroll) | yes |
  | phone, the same three cases | same | 0 / 0, **under the 61 px sticky bar** | ajax no, direct yes |

  So the scroll works on its own, but on the phone the comment's top sits under the bar. Fix it with
  CSS: `.comment { scroll-margin-top: … }`, at least the bar's height plus `env(safe-area-inset-top)`.
  `scrollIntoView` and native fragment scrolling both honour it. Don't use `:target` for the mark:
  `pushState` doesn't update it.
- **Hooks for the mark.**
  - Run one function from `htmx.onLoad`, which also covers the first page, and from `htmx:afterSettle`.
  - It reads `location.hash` (`/^#comment-(\d+)$/`) and `#pane [data-task-id]`.
  - If `location.pathname` is `/t/<that id>`, it remembers `{task, comment}`.
  - It (re)applies a mark class while the pane's task is the remembered one, and forgets it when the
    pane shows another task or none.
  - This survives redraws of the comments block (edits don't push a URL). Opening another task
    pushes a URL with no hash, which ends the mark. That's the "until the pane shows another task"
    in R10.
  - Re-scrolling by hand is only needed for the direct-load path if the plan doesn't trust the
    browser. The probe showed the browser does it.

## 4. Layout by width

- **Below 1100 px** (CSS:1760–1831): `.topbar` is a grid row above `.main`, `min-height: 52px +
  safe-area-top`. It holds the 44 × 44 mark button (`[data-open-drawer]`) and `#topbar-title` (flex
  1, ellipsis) (`layouts/app.html:12–17`). Its `padding-right` keeps `--s8` (64 px) + safe-area-right
  clear for the fixed `.loading` tile, 36 px at top right, z 60 (CSS:471–491, 1830). A topbar search
  button has to fit inside that reserve, or the reserve and the tile have to move. **On wide there's
  no top bar** (`display: none`, CSS:1753). The sidebar is always visible there, so a control in
  `.sidebar__top` or just under it is visible at once. Inside the drawer it's hidden below 1100 px,
  so the topbar control covers 720–1100 px as well as the phone.
- **Gap against R2: the phone task sheet covers the top bar.** At /t/<id> the sheet is
  `position: fixed; inset: 0; z-index: 40` (CSS:1858), above the topbar (z 15). Its bar holds back,
  done and trash; `.detail__close` and `.grow` are hidden (CSS:1880). A page with the sheet open
  therefore has no visible search control unless `.detail__bar` gets one on the phone too.
- **Rules to meet.** Touch and narrow screens: 44 px for `.btn`, `.icon-btn` and items
  (CSS:2013–2041); every field 16 px (CSS:2043–2048); safe-area padding at every edge (CSS:1743
  comment). `.dialog` is a centred card (CSS:1030–1048). On the phone it's a **bottom sheet** with
  `overflow-y: auto; overscroll-behavior: contain` and `--keyboard`-aware max-height (CSS:1985–1996).
  The probe measured `.dialog` at 393 px wide, bottom-anchored. A full-screen palette must override
  this or use its own class. Full-screen sheet styles exist only for `.pane` (CSS:1858–1869):
  `overscroll-behavior: contain`, `sheet-in`.
- **No body scroll lock exists, and none is needed.** `.app` is `100dvh` (CSS:162–168); `.view` and
  `.pane` scroll, and the window never does (the probe measured `scrollY` 0). A modal dialog makes
  the page inert. Give the results list `overflow-y: auto; overscroll-behavior: contain`.
  `--keyboard` (JS:577–586) gives the visible height above an iOS keyboard.

## 5. Static assets and the worker

- **How scripts load (`base.html:14–17`).** Classic `defer` scripts, in order: htmx, Sortable,
  `assets.JS`. There's an inline `<script>` at `base.html:14`. Cairn pages send no
  Content-Security-Policy; the only CSP is on attachment viewers (`routes/attachments.py:511`). So
  neither inline script nor `eval` is blocked. htmx's `hx-on` and `js:` would work, but nothing uses
  them.
- **A new `static/js/palette.js`.** Add `PALETTE = f"/static/js/palette.js?v={VERSION}"` to
  `assets.py`. Put it in `SHELL` (`assets.py:52`), and add `<script src="{{ assets.PALETTE }}" defer>`
  after `assets.JS`. `tests/test_pwa.py:118–125` asserts that every script a page loads is in
  `SHELL`. `VERSION` moves by itself: it's `__version__` plus a sha256 over every file under
  `static/` (`assets.py:20–28`). Loading it from `base.html` also puts it on the sign-in pages
  (`BARE_LAYOUT`). It should do nothing where there's no palette markup, or load from a block that
  only `layouts/app.html` fills. The other choice is to grow `cairn.js`, which needs no new SHELL
  entry.
- **What the worker caches (`templates/sw.js:32–53`).** Non-GET, cross-origin, and `/a/` or
  `/attachments` → not handled. `request.mode === "navigate"` → network, falling back to `/offline`.
  Otherwise `if (SHELL.includes(url.pathname + url.search))` → cache-first; **anything else is
  left to the browser**. A `/search?q=…` fragment or JSON fetch is never cached by the worker
  (§ Invariants § 8 holds). Cairn sets no global `Cache-Control`. The route should send `no-store`
  if the browser's HTTP cache matters.

## Risks for the plan

- **Every htmx swap is a view transition** (`globalViewTransitions`). While one runs (~250 ms),
  clicks hit `<html>` and are replayed (JS:119–144). Results swapped through htmx on each keystroke
  would animate and lag. Use `swap: "innerHTML transition:false"` on those swaps, or render them
  with `fetch` and the DOM.
- **Every htmx request feeds the global loader** (`.is-loading` after 300 ms, JS:336–348) unless the
  element sits inside `[hx-indicator]`. A text/plain 400, 403 or 413 raises a toast (JS:265–274).
  The search's page-token 400 must never get there (R6).
- **Staleness (R5).** `hx-sync="this:replace"` aborts the older request. A `fetch` with a sequence
  number or `AbortController` does the same. Enter must check that the shown results belong to the
  box's current text.
- **Closing before navigating.** On an Enter, the palette closes, native focus restore runs, then
  the swap replaces the view or pane. Return focus only on Esc or the chord (R1), not when a result
  is opened.
