#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# dependencies = ["pillow==13.0.0"]
# ///
"""Draw each site colour's copy of the app icons: `uv run bin/site-icons.py`, from the repo root.

A site's colour (CAIRN_SITE_COLOUR) picks `static/icons/<colour>/` over `static/icons/`. Each
copy is today's set with only the capstone recoloured, to the colour's `--<name>-dot` in
cairn.css (the value the in-page mark's capstone takes beside a project). Recolouring, rather
than redrawing, keeps the tile, the stones and their edges exactly as drawn. Run it again
whenever the icons or the dots change, and commit what it writes; the app never runs it.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image

STATIC = Path("src/cairn/web/static")
ICONS = STATIC / "icons"
CAPSTONE = (0xE8, 0x63, 0x4D)  # today's, in the PNGs and the SVG's light scheme
CAPSTONE_DARK = "#FF8A73"  # the SVG's dark scheme
PNGS = ("apple-touch-icon.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png")


def dots() -> dict[str, str]:
    css = (STATIC / "css" / "cairn.css").read_text()
    return dict(re.findall(r"--([a-z]+)-dot:\s*(#[0-9a-f]{6})", css))


def redness(rgb: tuple[int, ...]) -> int:
    """Red less blue: the capstone reads about 155, the warm-grey stones and tile under 25."""
    return rgb[0] - rgb[2]


def recolour(image: Image.Image, target: tuple[int, int, int]) -> Image.Image:
    """The capstone in `target`. An edge pixel is a blend of the capstone and what is behind
    it; its share of the capstone, read from its redness against the background beside it on
    the same row, carries over to the new colour, so the edges stay as smooth as they were."""
    image = image.convert("RGBA")
    px = image.load()
    width, height = image.size
    near = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if px[x, y][3] and sum(abs(a - b) for a, b in zip(px[x, y][:3], CAPSTONE, strict=True)) < 30
    ]
    left = max(min(x for x, _ in near) - 2, 0)
    right = min(max(x for x, _ in near) + 2, width - 1)
    top = max(min(y for _, y in near) - 2, 0)
    bottom = min(max(y for _, y in near) + 2, height - 1)
    for y in range(top, bottom + 1):
        behind = redness(px[left, y]) if px[left, y][3] else 0
        for x in range(left, right + 1):
            r, g, b, a = px[x, y]
            if not a:
                continue
            share = min(max((redness((r, g, b)) - behind) / (redness(CAPSTONE) - behind), 0), 1)
            new = (
                round(v + share * (t - c))
                for v, t, c in zip((r, g, b), target, CAPSTONE, strict=True)
            )
            px[x, y] = (*(min(max(v, 0), 255) for v in new), a)
    return image


def main() -> None:
    svg = (ICONS / "favicon.svg").read_text()
    for name, dot in dots().items():
        target = tuple(int(dot[i : i + 2], 16) for i in (1, 3, 5))
        out = ICONS / name
        out.mkdir(exist_ok=True)
        for png in PNGS:
            source = Image.open(ICONS / png)
            recolour(source, target).convert(source.mode).save(out / png, optimize=True)
        ico = Image.open(ICONS / "favicon.ico")
        sizes = sorted(ico.ico.sizes())  # each size recoloured as drawn, never scaled
        frames = [recolour(ico.ico.getimage(size), target) for size in sizes]
        frames[-1].save(out / "favicon.ico", sizes=sizes, append_images=frames[:-1])
        light = f".cap{{fill:#{bytes(CAPSTONE).hex().upper()}}}"
        (out / "favicon.svg").write_text(
            svg.replace(light, f".cap{{fill:{dot}}}").replace(
                f".cap{{fill:{CAPSTONE_DARK}}}", f".cap{{fill:{dot}}}"
            )
        )
        print(name, dot)


if __name__ == "__main__":
    main()
