"""The static shell (B18): what every page loads, under one version.

`VERSION` is the app's version plus a short digest of everything under `static/`, so any
deploy that changes a file changes it, even without a version bump. Pages ask for the
stylesheet and Cairn's script with `?v=<VERSION>`, and the service worker (`/sw.js`)
precaches exactly `shell(colour)` in a cache named for it, deleting older caches when it takes
over; the site's colour only picks which copy of the icons it lists.
Nothing here is a page, a fragment or an answer: only files that are the same for everyone.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from cairn import __version__

STATIC = Path(__file__).parent / "static"


def _digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in STATIC.rglob("*") if p.is_file()):
        digest.update(path.relative_to(STATIC).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


VERSION = f"{__version__}-{_digest()}"

# The vendored scripts carry their own versions; base.html asks for these same URLs.
HTMX = "/static/js/htmx.min.js?v=2.0.11"
SORTABLE = "/static/js/Sortable.min.js?v=1.15.7"
IDIOMORPH = "/static/js/idiomorph-ext.min.js?v=0.8.0"
CSS = f"/static/css/cairn.css?v={VERSION}"
JS = f"/static/js/cairn.js?v={VERSION}"
PALETTE = f"/static/js/palette.js?v={VERSION}"

# The app icons, in `static/icons/`, and a copy for each site colour in `static/icons/<colour>/`
# with the capstone in that colour (`bin/site-icons.py` draws them).
ICONS = [
    "favicon.ico",
    "favicon.svg",
    "apple-touch-icon.png",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
]


def icons(colour: str = "") -> str:
    """Where a site's icons are: today's, or its colour's copy (CAIRN_SITE_COLOUR)."""
    return f"/static/icons/{colour}/" if colour else "/static/icons/"


OFFLINE = "/offline"

# The page colour (--bg in cairn.css) in each scheme: the manifest's and the theme-color metas',
# so the installed app's bars and splash screen match the page.
THEME_LIGHT = "#f6f5f3"
THEME_DARK = "#161618"

FONT = "/static/fonts/nunito-800.woff2"


def shell(colour: str = "") -> list[str]:
    """What the service worker precaches for a site: the same for everyone on it."""
    head = [CSS, JS, PALETTE, HTMX, IDIOMORPH, SORTABLE, FONT]
    return [*head, *(icons(colour) + n for n in ICONS), OFFLINE]
