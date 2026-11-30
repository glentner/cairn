"""Attachments (B22): files Cairn stores and links to things kept elsewhere, on a task or a
project, in one list.

A file's bytes are a `blob` (one row per distinct content, `cairn.files.Store` on disk); an
`attachment` names a blob or carries a URL, and a display name. Who sees an attachment is who
sees its task or project (`cairn.db.visibility`); who adds, renames or trashes one is
`can_edit` on its task (`Action.TASK`) or project (`Action.PROJECT`), asked by the routes.
Trash is soft (`trashed_at`) and restorable; every add, rename, trash and restore is an
activity row on the task or project, written by `log` in the same transaction.

`upkeep` is the scheduler's: it marks blobs no attachment names, and removes those unnamed
for 30 days (file and row), so a restore of a recent backup still finds its files. Its slow
disk work (walking `files/`, reading strays, clearing old partials) runs outside the write
lock; only the row changes, and the unlink of each blob whose row goes with it, run inside
(`sweep`), so an upload naming the same bytes can't slip between the two.
`verify` checks that every blob a database names is on disk with the right hash (a backup
run asks it of its fresh copy).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from cairn import files
from cairn.db import Database, activity, now
from cairn.db.activity import Actor

NAME_MAX = 255
GRACE_DAYS = 30

_COLUMNS = """
SELECT a.id, a.task_id, a.project_id, a.kind, a.blob_id, a.url, a.name, a.added_by,
       a.added_at, a.trashed_at, a.trashed_by, u.display_name AS added_by_name,
       b.sha256, b.bytes, b.mime
  FROM attachment a
  JOIN user u ON u.id = a.added_by
  LEFT JOIN blob b ON b.id = a.blob_id
"""


class Invalid(ValueError):
    """An attachment that can't be stored as asked; the message is for the person."""


@dataclass(frozen=True)
class Target:
    """What an attachment hangs on: a task or a project."""

    kind: str  # "task" or "project"
    id: int

    @property
    def column(self) -> str:
        return f"{self.kind}_id"


def target_of(row: sqlite3.Row) -> Target:
    return (
        Target("task", row["task_id"]) if row["task_id"] else Target("project", row["project_id"])
    )


def of(conn: sqlite3.Connection, target: Target, *, trashed: bool = False) -> list[sqlite3.Row]:
    """A task's or project's attachments, oldest first; the trashed ones instead with
    `trashed=True`."""
    state = "IS NOT NULL" if trashed else "IS NULL"
    return conn.execute(
        _COLUMNS + f" WHERE a.{target.column} = ? AND a.trashed_at {state} ORDER BY a.id",
        (target.id,),
    ).fetchall()


def get(conn: sqlite3.Connection, attachment_id: int) -> sqlite3.Row | None:
    return conn.execute(_COLUMNS + " WHERE a.id = ?", (attachment_id,)).fetchone()


def count(conn: sqlite3.Connection, target: Target) -> int:
    return conn.execute(
        f"SELECT count(*) FROM attachment WHERE {target.column} = ? AND trashed_at IS NULL",
        (target.id,),
    ).fetchone()[0]


def clean_name(name: str | None, fallback: str) -> str:
    """A display name: one line, trimmed, at most `NAME_MAX` characters."""
    text = " ".join("".join(c if c.isprintable() else " " for c in (name or "")).split())
    text = text or " ".join(fallback.split()) or "Untitled"
    return text[:NAME_MAX]


def add_file(
    conn: sqlite3.Connection,
    who: Actor,
    target: Target,
    received: files.Received,
    name: str,
) -> int:
    """Name a received file on the target, its blob row made if this content is new."""
    blob = conn.execute(
        "INSERT INTO blob (sha256, bytes, mime) VALUES (?, ?, ?)"
        " ON CONFLICT (sha256) DO UPDATE SET unreferenced_since = NULL RETURNING id",
        (received.sha256, received.bytes, received.mime),
    ).fetchone()[0]
    return _add(conn, who, target, kind="file", blob_id=blob, url=None, name=name)


def add_link(
    conn: sqlite3.Connection, who: Actor, target: Target, url: str, name: str | None
) -> int:
    """A link on the target. The URL must be http(s) (`files.clean_url`); it is never
    fetched."""
    try:
        url = files.clean_url(url)
    except files.BadLink as error:
        raise Invalid(str(error)) from error
    return _add(
        conn,
        who,
        target,
        kind="link",
        blob_id=None,
        url=url,
        name=clean_name(name, files.link_name(url)),
    )


def _add(
    conn: sqlite3.Connection,
    who: Actor,
    target: Target,
    *,
    kind: str,
    blob_id: int | None,
    url: str | None,
    name: str,
) -> int:
    attachment_id = conn.execute(
        f"INSERT INTO attachment ({target.column}, kind, blob_id, url, name, added_by)"
        " VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
        (target.id, kind, blob_id, url, name, who.user_id),
    ).fetchone()[0]
    log(conn, who, target, None, ref(get(conn, attachment_id)))
    return attachment_id


def rename(conn: sqlite3.Connection, who: Actor, attachment: sqlite3.Row, name: str) -> None:
    name = clean_name(name, attachment["name"])
    if name == attachment["name"]:
        return
    conn.execute("UPDATE attachment SET name = ? WHERE id = ?", (name, attachment["id"]))
    log(conn, who, target_of(attachment), ref(attachment), ref(get(conn, attachment["id"])))


def trash(conn: sqlite3.Connection, who: Actor, attachment: sqlite3.Row) -> None:
    if attachment["trashed_at"]:
        return
    conn.execute(
        "UPDATE attachment SET trashed_at = ?, trashed_by = ? WHERE id = ?",
        (now(), who.user_id, attachment["id"]),
    )
    log(conn, who, target_of(attachment), ref(attachment), None)


def restore(conn: sqlite3.Connection, who: Actor, attachment: sqlite3.Row) -> None:
    if not attachment["trashed_at"]:
        return
    conn.execute(
        "UPDATE attachment SET trashed_at = NULL, trashed_by = NULL WHERE id = ?",
        (attachment["id"],),
    )
    log(conn, who, target_of(attachment), None, {**ref(attachment), "restored": True})


def ref(row: sqlite3.Row) -> dict[str, Any]:
    """An attachment as the activity log keeps it."""
    return {"id": row["id"], "kind": row["kind"], "name": row["name"]}


def log(
    conn: sqlite3.Connection, who: Actor, target: Target, before: Any, after: Any
) -> int | None:
    """One activity row, field `attachment`, on the task or the project it hangs on."""
    if target.kind == "task":
        return activity.task(conn, who, target.id, "attachment", before, after)
    return activity.project(conn, who, target.id, "attachment", before, after)


# Upkeep -------------------------------------------------------------------------------------


def strays(conn: sqlite3.Connection, store: files.Store) -> list[tuple[str, int, str]]:
    """Files on disk no blob row names (left by a restore of an older backup, or an upload
    whose row never came): hash, size and type each. Reads only; for outside the write lock."""
    known = {r[0] for r in conn.execute("SELECT sha256 FROM blob")}
    found = []
    for sha in store.stored():
        if sha in known:
            continue
        try:
            size = store.path(sha).stat().st_size
            found.append((sha, size, files.detect(store.read_head(sha, files.SNIFF))))
        except FileNotFoundError:
            continue  # removed since the walk
    return found


def sweep(
    conn: sqlite3.Connection,
    store: files.Store,
    *,
    found: Iterable[tuple[str, int, str]] = (),
    at: datetime | None = None,
    grace_days: int = GRACE_DAYS,
) -> list[str]:
    """The row changes of upkeep, inside a write: give `found` strays (`strays`) a row, mark
    blobs no attachment names (trashed ones still do), unmark any named again, and remove
    those unnamed for `grace_days` (file, then row). Returns the hashes removed."""
    at = at or datetime.now(UTC)
    stamp = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.executemany(
        "INSERT INTO blob (sha256, bytes, mime, unreferenced_since) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (sha256) DO NOTHING",
        [(sha, size, mime, stamp) for sha, size, mime in found],
    )
    unnamed = "NOT EXISTS (SELECT 1 FROM attachment a WHERE a.blob_id = blob.id)"
    conn.execute(
        f"UPDATE blob SET unreferenced_since = ? WHERE unreferenced_since IS NULL AND {unnamed}",
        (stamp,),
    )
    conn.execute(f"UPDATE blob SET unreferenced_since = NULL WHERE NOT {unnamed}")
    cutoff = (at - timedelta(days=grace_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    doomed = conn.execute(
        f"SELECT id, sha256 FROM blob WHERE unreferenced_since <= ? AND {unnamed}", (cutoff,)
    ).fetchall()
    for row in doomed:
        store.remove(row["sha256"])
        conn.execute("DELETE FROM blob WHERE id = ?", (row["id"],))
    return [row["sha256"] for row in doomed]


def upkeep(
    db: Database, store: files.Store, *, at: datetime | None = None, grace_days: int = GRACE_DAYS
) -> list[str]:
    """The scheduler's blob upkeep: `strays` and the partials a crash left (a day old) outside
    the write lock, `sweep` inside it. Returns the hashes removed."""
    at = at or datetime.now(UTC)
    found = strays(db.read, store)
    with db.write() as conn:
        removed = sweep(conn, store, found=found, at=at, grace_days=grace_days)
    store.clear_partials(older_than=(at - timedelta(days=1)).timestamp())
    return removed


def verify(conn: sqlite3.Connection, store: files.Store) -> list[str]:
    """Every blob this database names, checked on disk: present, and its bytes hash to its
    name. Returns one line per problem; empty when all are good."""
    problems = []
    for row in conn.execute("SELECT sha256, bytes FROM blob ORDER BY id"):
        actual = store.hash_of(row["sha256"])
        if actual is None:
            problems.append(f"missing {row['sha256'][:12]}")
        elif actual != row["sha256"]:
            problems.append(f"corrupted {row['sha256'][:12]}")
    return problems
