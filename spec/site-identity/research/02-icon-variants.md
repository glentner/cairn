# 02 — A colour's icons, drawn from today's

A lab under `$TMPDIR`, outside the repo; nothing from it is committed but what this brief says.

## Today's set

| File | Format | Background | Capstone |
|---|---|---|---|
| `favicon.ico` | ICO, 16 and 32 px, RGBA | transparent | `#E8634D` |
| `favicon.svg` | SVG, `prefers-color-scheme` | transparent | `#E8634D`, dark `#FF8A73` |
| `apple-touch-icon.png` | 180 px, RGB | the light tile | `#E8634D` |
| `icon-192.png`, `icon-512.png` | RGBA | the rounded light tile | `#E8634D` |
| `icon-maskable-512.png` | 512 px, RGB | the light tile, full bleed | `#E8634D` |

No source for the PNGs is in the repo (they came from the identity study). The twelve colours'
single values are `--<name>-dot` in `cairn.css`, the value the in-page mark's capstone already
takes beside a project (`.cairn .cap { fill: var(--tint-dot, …) }`).

## Method: recolour, don't redraw

Redrawing the tile and stones would change the unset site's icons or draw the coloured ones
differently. Recolouring today's files changes only the capstone:

- the capstone is the only saturated shape; the stones and tile are warm greys. On `f(p) = R − B`
  the capstone reads 155 and everything else 6–23;
- an edge pixel is a blend `p = a·c + (1 − a)·b` of the capstone `c` and what is behind it `b`.
  With `a = (f(p) − f(b)) / (f(c) − f(b))`, clamped to [0, 1], the recoloured pixel is
  `p + a·(t − c)` for the target `t`: the same blend with `t` in place of `c`;
- only inside the capstone's box (pixels within 30 of `c`, grown 2 px), with `b` the box's left
  edge on the same row (the tile's gradient is vertical); on a transparent icon `f(b) = 0` and
  alpha is kept;
- the SVG is text: both `.cap` fills become the colour's dot, one value for both schemes, as the
  in-page mark does.

Pillow reads and writes every format (the ICO at 16 and 32). It is needed only by the script that
draws the variants, run once by hand, never by the app or its tests.

## Result

- Every colour, contact sheet and 6× zooms of the 512 and the 180: clean edges, no coral fringe,
  the stones and tile untouched.
- **Size:** 72 files, 573,024 bytes in all (about 48 KB a colour; the two 512s are 33 KB of it).
  The repo's `static/` is about 330 KB today. `assets.VERSION` hashes them at import (about 1 ms).
