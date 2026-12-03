# 03 — The handle's gesture, and widths through a redraw

Scope: dragging, the arrow keys and the double-click, saving once (R10), and how a width the
page shows survives `list-region-refresh`'s morph. Read: `src/cairn/web/static/js/cairn.js`
(the morph callbacks, `held`, `land`/`put`/`heldRedraw`/`dropHeld`, turns, the pane handle),
`templates/components/pane_handle.html`, `spec/list-region-refresh/PLAN.md` § 7. Revised after
the adversarial review (F5, F8).

## The precedent: the pane's handle

`.pane-handle` is a focusable `role="separator"`: pointer capture on `pointerdown`, a document
`pointermove`, save on `pointerup`/`pointercancel`, double-click resets, arrows move it 16 px
(Shift 64), `describeHandle` writes `aria-valuenow`/`-min`/`-max`/`-text` after each settle and
resize. Its width is a var on `<html>`, outside the morph, kept in `localStorage`. The column
handle copies the gesture and the description; only where the width lives differs.

## Why the width can't just be set and forgotten

The column's width is a variable in the `.list`'s `style`, inside `#view`, which every redraw
morphs. Three ways a redraw meets a width the page has set and the server has not drawn:

1. **Mid-drag.** A redraw lands while the pointer is still down (one in flight when the drag
   began). Idiomorph copies the drawn `style` over the live one: the column snaps back until
   the next `pointermove`.
2. **After the drop, before the save's answer.** Changes take turns: the save waits behind a
   change already in flight, whose answer was drawn before the save. It lands first and the
   column snaps back for one round trip.
3. **The save's own answer.** Drawn after the save: agrees.

`put()` holds a redraw while `Sortable.dragged`, because a morph disturbs Sortable's own nodes
(list-region-refresh § 7). A column drag owns no nodes the morph disturbs — only one property's
value — and holding the whole redraw would leave case 2 open.

## First choice evaluated: the handle as `<input type="range">` (F8)

The foreman's preference: make each handle a range input (min/max the bounds, value the drawn
width), so the morph's existing rule for a field changed from what was drawn keeps it, and the
keys, the name and the `change` event come from the platform. Probed against the vendored htmx
2.0.11 + Idiomorph 0.8.0 in Chromium's headless shell (static page, lab under `$TMPDIR`):

| what | result |
|---|---|
| a held range input through a morph drawn before the save (value 200, drawn 112) | the input keeps 200; **the list's `--w-due` goes back to 112px** |
| a range for an unset column (no `value` drawn: the task column's `1fr`, an unset Assignee or Due) | value `744` (the midpoint), `defaultValue` `""` |
| three ArrowRight keydowns, one keyup, `step` 1 | `input, change` ×3: three `change` events; the value moves 1 px a press; Shift+Arrow also 1 px |
| `step="16"`, a drag sets 213 | sanitized to 208 |

So it can't carry this:

1. **The width isn't the input's value.** The grid reads a variable on `.list`; the held rule
   keeps the input and nothing else, so the column snaps back exactly as before. Keeping it
   would still need a list-level copy of the width — the sibling rule this design was asked to
   avoid, plus an input.
2. **Unset columns have no drawn width.** The server can't know a `1fr` or a container
   default, so the input would draw no value: its value is the midpoint and its `defaultValue`
   is empty, which the held rule reads as changed — every unset column's handle would be held
   from the first load, and its `aria-valuenow` wrong. Setting the value from script makes it
   held too (and sets the dirty-value flag, after which the drawn attribute no longer moves it).
3. **The keys and `change` don't fit R5/R10.** Chromium fires `change` on every keydown, so a
   held key would save on every repeat; the arrows move 1 px (R5's "narrow or widen" by a
   useful step needs a script), and `step` 16 would quantize every drag to 16 px.

The handle stays a `role="separator"` span, like the pane's, with the gesture below.

## The held-widths rule (a sibling of the held-field rule)

Named as its own rule beside the held-field one, in the morph's comment: **a width the page set
is kept through any redraw until a drawn list agrees with it, or its save is refused.** Each
`.list` keeps a map, variable → integer px, of widths the page set:

- **Kept:** the morph's `beforeNodeMorphed`, for a `.list`, writes each held width onto a drawn
  list that disagrees, before Idiomorph copies its attributes.
- **Retired on agreement:** a drawn list with the same value retires the entry.
- **Retired on refusal:** a save's settlement retires its entry if it still holds the value that
  save sent (a refused save: the toast already shows it; a newer drag of the same column is not
  undone by an older answer).
- **Integers only:** every width is rounded when set, so "agrees" is a string compare of
  `<n>px`.

**Probe (Chromium, the vendored htmx + Idiomorph, static page):** page sets `--w-a: 200px`,
held; a morph drawn with 156 px keeps 200 px and the new children; the list node and the handle
node are the same objects after the morph (capture survives); a morph drawn with 200 px retires
the entry; a later morph drawn without `--w-a` unsets it.

## The gesture

- **Drag:** `pointerdown` (button 0, wide only) on `.list__handle` captures the pointer and
  caches, for the drag, the column's key and variable (`data-col`, `data-var`), the drawn width
  (its head cell's box less its left padding: for the task column the pinned cell's content box
  starts at the grid's first line) and the bounds from the handle's `aria-valuemin`/`-max`
  (drawn by the server: one source). `pointermove` sets the variable, rounded and clamped, and
  holds it. `pointerup` saves once if the width changed (R10); a click without movement saves
  nothing, so the double-click's two clicks never store a width. `pointercancel` puts the start
  back and drops the entry.
- **Keys (R5):** Left/Right ±16 px, Shift ±64, rounded, clamped, held; saved on the arrow's
  `keyup`, and on `blur` if a width is held unsaved (a key released after focus left).
- **Double-click (R4):** drops the held entry and posts `width=""`; the redraw draws the
  column's fallback (the project's default, else its starting width, else the CSS default).
- **Saving** is `htmx.ajax("POST", …, {source: list, swap: "none"})`, so it takes its turn with
  the other changes and its redraw lands through `land()` like a sorted pick's.
- **Description:** `aria-valuenow`/`-text` from the measured width, after each settle, resize
  and move (the morph drops them; settle puts them back), as `describeHandle` does.

## Touch (F5)

Handles show from 720 px, tablets included. § 8 wants 44 px targets: on `pointer: coarse` the
handle gets a 44 px ring centred in the 8 px gap, so it reaches 22 − 4 = 18 px into the cell on
each side. Stacking, top to bottom: a field's column-menu chevron ring, then the handle's ring,
then the sort button's ring — the menu keeps its whole target, and a tap on a name's outer 18 px
resizes rather than sorts. The 80 px minimum for every column but the task column keeps a whole
44 px sort target between its two handles (80 − 2 × 18 = 44). The coarse block's comment ("no
ring reaches into the next column") is amended to say so.
