"""The health check. Home (`/`) lives with the projects, in `routes/projects.py`."""

from __future__ import annotations

from cairn.web.http import DB, get


@get("/healthz", exclude_from_auth=True, exclude_from_csrf=True)
def healthz(db: DB) -> dict[str, str | int]:
    """For the container's HEALTHCHECK: the database answers and is migrated."""
    db.read.execute("SELECT 1").fetchone()
    return {"status": "ok", "schema": db.version}


ROUTES = [healthz]
