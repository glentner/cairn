"""The home page and the health check."""

from __future__ import annotations

from litestar import Request
from litestar.response import Template

from cairn.web.http import DB, get, page


@get("/healthz", exclude_from_auth=True, exclude_from_csrf=True)
def healthz(db: DB) -> dict[str, str | int]:
    """For the container's HEALTHCHECK: the database answers and is migrated."""
    db.read.execute("SELECT 1").fetchone()
    return {"status": "ok", "schema": db.version}


@get("/")
def home(request: Request) -> Template:
    return page(request, "home.html")


ROUTES = [healthz, home]
