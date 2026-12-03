"""`/admin`: People (doors and accounts), and System (database and backups)."""

from __future__ import annotations

from typing import Any

from litestar import Request
from litestar.connection import ASGIConnection
from litestar.exceptions import PermissionDeniedException
from litestar.handlers import BaseRouteHandler
from litestar.response import Redirect, Template

from cairn import backup
from cairn.auth import doors as door_service
from cairn.db import doors, users
from cairn.web.http import DB, Config, Form, FromPath, checked, fragment, get, page, post


def admins_only(connection: ASGIConnection[Any, Any, Any, Any], _: BaseRouteHandler) -> None:
    if not connection.user.is_admin:
        raise PermissionDeniedException("Only admins can do that.")


@get("/admin", guards=[admins_only])
def admin_home() -> Redirect:
    return Redirect("/admin/people")


@get("/admin/people", guards=[admins_only])
def people(request: Request, db: DB) -> Template:
    return page(request, "admin/people.html", **_people_context(db))


@post("/admin/doors", guards=[admins_only])
def invite(request: Request, db: DB, config: Config, data: Form) -> Template:
    try:
        door = door_service.make(
            db,
            config,
            purpose="join",
            email=data.get("email", ""),
            is_admin=checked(data, "admin"),
            note=data.get("note", ""),
            created_by=request.user.id,
        )
    except door_service.DoorError as error:
        return fragment("admin/door_made.html", error=str(error), **_people_context(db))
    return fragment("admin/door_made.html", door=door, **_people_context(db))


@post("/admin/users/{user_id:int}/reset", guards=[admins_only])
def reset(request: Request, db: DB, config: Config, user_id: FromPath[int]) -> Template:
    person = users.get(db.read, user_id)
    door = door_service.make(
        db, config, purpose="reset", email=person.email, created_by=request.user.id
    )
    return fragment("admin/door_made.html", door=door, **_people_context(db))


@post("/admin/doors/{door_id:int}/revoke", guards=[admins_only])
def revoke(db: DB, door_id: FromPath[int]) -> Template:
    with db.write() as conn:
        doors.revoke(conn, door_id)
    return fragment("admin/doors_table.html", **_people_context(db))


@post("/admin/users/{user_id:int}", guards=[admins_only])
def change_user(request: Request, db: DB, user_id: FromPath[int], data: Form) -> Template:
    """Make or unmake an admin; disable or enable. Nobody can strand the server."""
    error = None
    with db.write() as conn:
        person = users.get(conn, user_id)
        if "admin" in data:
            make_admin = data["admin"] == "1"
            if not make_admin and person.is_admin and users.admin_count(conn) <= 1:
                error = "Cairn needs at least one admin."
            else:
                users.set_admin(conn, user_id, make_admin)
        if "disabled" in data:
            disable = data["disabled"] == "1"
            if disable and user_id == request.user.id:
                error = "You can't disable yourself."
            elif disable and person.is_admin and users.admin_count(conn) <= 1:
                error = "Cairn needs at least one admin."
            else:
                users.set_disabled(conn, user_id, disable)
    return fragment("admin/people_table.html", error=error, **_people_context(db))


@get("/admin/system", guards=[admins_only])
def system(request: Request, db: DB, config: Config) -> Template:
    return page(request, "admin/system.html", **_system_context(db, config))


@post("/admin/system/backup", guards=[admins_only])
def back_up_now(db: DB, config: Config) -> Template:
    """The same function the scheduler runs."""
    error = None
    try:
        backup.run(
            db, config.backups, keep=config.backup_keep, files=config.files, bucket=config.bucket
        )
    except backup.BackupError as failure:
        error = str(failure)
    # `made`: the answer's notice drops a small cairn in (B17's motion for Back up now).
    return fragment(
        "admin/backups.html", error=error, made=error is None, **_system_context(db, config)
    )


def _system_context(db: DB, config: Config) -> dict[str, Any]:
    conn = db.read
    size = conn.execute(
        "SELECT page_count * page_size FROM pragma_page_count(), pragma_page_size()"
    ).fetchone()[0]
    wal = config.database.with_name(config.database.name + "-wal")
    counts = {
        table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        for table in ("user", "team", "project", "task", "comment", "field")
    }
    return {
        "database": config.database,
        "size": size,
        "wal_size": wal.stat().st_size if wal.exists() else 0,
        "schema": db.version,
        "counts": counts,
        "backups": backup.listing(config.backups),
        "runs": backup.last_runs(conn, limit=8),
        "interval": config.backup_interval,
        "keep": config.backup_keep,
        "bucket": config.bucket,
        # The newest copy that finished; runs that copy nothing (the backup a migration takes, a
        # run that failed) don't hide it.
        "last_copy": conn.execute(
            "SELECT copy_finished_at, copy_ok, copy_error FROM backup_run"
            " WHERE copy_finished_at IS NOT NULL ORDER BY id DESC LIMIT 1"
        ).fetchone(),
    }


def _people_context(db: DB) -> dict[str, Any]:
    return {"people": users.everyone(db.read), "doors": doors.recent(db.read)}


ROUTES = [admin_home, people, invite, reset, revoke, change_user, system, back_up_now]
