# 03 — The handle's gesture, and widths through a redraw

Scope: dragging, the arrow keys and the double-click, saving once (R10), and how a width the
page shows survives `list-region-refresh`'s morph. Read: `src/cairn/web/static/js/cairn.js`
(the morph callbacks, `held`, `land`/`put`/`heldRedraw`/`dropHeld`, turns, the pane handle),
`templates/components/pane_handle.html`, `spec/list-region-refresh/PLAN.md` § 7.

## The precedent: the pane's handle

`.pane-handle` is a focusable `role="separator"`: pointer capture on `pointerdown`, a document
`pointermove`, save on `pointerup`/`pointercancel`, double-click resets, arrows move it 16 px
(Shift 64), `describeHandle` writes `aria-valuenow`/`-min`/`-max`/`-text` after each settle and
resize. Its width is a var on `<html>`, outside the morph, kept in `localStorage`. The column
handle copies the gesture and the description; only where the width lives differs.

## Why the width can't just be set and forgotten

The column's width is a var in the `.list`'s `style`, inside `#view`, which every redraw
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
value — so holding the whole redraw would be the wrong tool, and would leave case 2 open.

## The rule that already covers it

cairn.js: a redraw "never undoes what the person holds and hasn't sent: a field, box or choice
changed from what was drawn (`held`, the page's value kept until one drawn agrees with it)".
A width the person set is exactly that. Extend the rule: the list keeps the widths the page
set (`held` per list: var → px) and, in `beforeNodeMorphed`, a drawn `.list` that disagrees
gets them written onto it before Idiomorph copies its attributes; one that agrees retires the
entry. The drag survives the merge (R10's first branch); `put`'s hold stays Sortable's alone.

**Probe (Chromium, the vendored htmx 2.0.11 + idiomorph 0.8.0, static page):** page sets
`--w-a: 200px`, held; a morph drawn with 156 px keeps 200 px and the new children; the list
node and the handle node are the same objects after the morph (capture survives); a morph
drawn with 200 px retires the entry; a later morph drawn without `--w-a` unsets it.

An entry also retires when its save fails (the toast already shows the refusal): on the save's
settlement, if the entry still holds the value that save sent, it is dropped, so a newer drag
of the same column is never undone by an older answer.

## The gesture

- **Drag:** `pointerdown` (button 0, wide only) on `.list__handle` captures the pointer, reads
  the column's drawn width (its head cell's box less its left padding: for the task column the
  pinned cell's content box starts at the grid's first line) and the handle's bounds from its
  `aria-valuemin`/`-max` (drawn by the server: one source). `pointermove` sets the var, clamped.
  `pointerup` saves once if the width changed (R10); a click without movement saves nothing,
  so the double-click's two clicks never store a width. A `pointercancel` puts the start back.
- **Keys (R5):** Left/Right ±16 px, Shift ±64, clamped; the save goes on `keyup`, so a held key
  saves once at its release.
- **Double-click (R4):** clears the held entry and posts `width=""`; the redraw draws the
  column's fallback (the project's default, else its starting width, else the CSS default).
- **Saving** is `htmx.ajax("POST", …, {source: list, swap: "none"})`, so it takes its turn with
  the other changes and its redraw lands through `land()` like a sorted pick's.
- **Description:** `aria-valuenow`/`-text` from the measured width, after each settle, resize
  and move (the morph drops them; settle puts them back), as `describeHandle` does.

## Touch

Handles show from 720 px, tablets included. § 8 wants 44 px targets: on `pointer: coarse` the
handle gets a 44 px ring centred on the column edge, above the names' sort rings, so a tap on a
name's outer 22 px resizes instead of sorting. The 72 px floor keeps a 44 px sort ring whole in
the narrowest column. Flagged as a deviation (the existing comment: "no ring reaches into the
next column").
