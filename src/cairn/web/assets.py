"""The static shell (B18): what every page loads, under one version.

`VERSION` is the app's version plus a short digest of everything under `static/`, so any
deploy that changes a file changes it, even without a version bump. Pages ask for the
stylesheet and Cairn's script with `?v=<VERSION>`, and the service worker (`/sw.js`)
precaches exactly `SHELL` in a cache named for it, deleting older caches when it takes over.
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
CSS = f"/static/css/cairn.css?v={VERSION}"
JS = f"/static/js/cairn.js?v={VERSION}"
PALETTE = f"/static/js/palette.js?v={VERSION}"

ICONS = [
    "/static/icons/favicon.ico",
    "/static/icons/favicon.svg",
    "/static/icons/apple-touch-icon.png",
    "/static/icons/icon-192.png",
    "/static/icons/icon-512.png",
    "/static/icons/icon-maskable-512.png",
]

OFFLINE = "/offline"

# The page colour (--bg in cairn.css) in each scheme: the manifest's and the theme-color metas',
# so the installed app's bars and splash screen match the page.
THEME_LIGHT = "#f6f5f3"
THEME_DARK = "#161618"

SHELL = [CSS, JS, PALETTE, HTMX, SORTABLE, "/static/fonts/nunito-800.woff2", *ICONS, OFFLINE]
