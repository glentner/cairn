"""The health check, and what makes Cairn installable (B18): the web app manifest, the service
worker and the offline page. All four are public and the same for everyone. Home (`/`) lives
with My Tasks, in `routes/mine.py`."""

from __future__ import annotations

import json

from litestar import Response
from litestar.response import Template

from cairn.config import Settings
from cairn.web import assets
from cairn.web.http import DB, Config, get


def manifest_for(config: Settings) -> dict:
    """The web app manifest: what an installed copy of this site is called and looks like."""
    icons = assets.icons(config.site_colour)
    return {
        "id": "/",
        "name": config.site_name,
        "short_name": config.site_name,
        "description": "A soft, self-hosted project tracker for small teams.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "theme_color": assets.THEME_LIGHT,
        "background_color": assets.THEME_LIGHT,
        # Chromium reads a dark-scheme override here; everyone else ignores it, and the
        # theme-color metas in base.html carry both schemes to Safari.
        "user_preferences": {
            "color_scheme_dark": {
                "theme_color": assets.THEME_DARK,
                "background_color": assets.THEME_DARK,
            }
        },
        "icons": [
            {"src": f"{icons}icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": f"{icons}icon-512.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": f"{icons}icon-maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }


PUBLIC = {"exclude_from_auth": True, "exclude_from_csrf": True}


@get("/healthz", **PUBLIC)
def healthz(db: DB) -> dict[str, str | int]:
    """For the container's HEALTHCHECK: the database answers and is migrated."""
    db.read.execute("SELECT 1").fetchone()
    return {"status": "ok", "schema": db.version}


@get("/manifest.webmanifest", **PUBLIC)
def manifest(config: Config) -> Response:
    return Response(
        json.dumps(manifest_for(config), indent=2),
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@get("/sw.js", **PUBLIC)
def service_worker(config: Config) -> Template:
    """The worker, rendered with this deploy's version and shell. Browsers check it for
    updates on every navigation, so it is never cached; its scope is the whole site."""
    return Template(
        "sw.js",
        context={
            "cache": f"cairn-shell-{assets.VERSION}",
            "shell": assets.shell(config.site_colour),
        },
        media_type="text/javascript",
        headers={"Cache-Control": "no-cache, max-age=0", "Service-Worker-Allowed": "/"},
    )


@get("/offline", **PUBLIC)
def offline() -> Template:
    """What the worker shows a navigation that can't reach the server. Static: no session,
    no CSRF token, nothing from the database, so the precached copy is never stale."""
    return Template("offline.html", headers={"Cache-Control": "no-cache"})


ROUTES = [healthz, manifest, service_worker, offline]
