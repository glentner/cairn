"""Attachments (B22) as the interface shows them: one `Item` per attachment, with its kind,
icons, size and viewer worked out, and the lists a task's pane or a project's sheet draws
(`components/attachments.html`)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from cairn import files
from cairn.db import attachments
from cairn.db.attachments import Target


@dataclass(frozen=True)
class Item:
    """An attachment as the interface shows it."""

    id: int
    kind: str  # "file" or "link"
    name: str
    type: str  # files.PDF, files.TABLE, …
    type_label: str
    provider: files.Provider | None
    url: str | None
    host: str
    bytes: int | None
    mime: str | None
    viewer: str | None
    added_by_name: str
    added_at: str
    trashed_at: str | None
    target: Target


def item(row: sqlite3.Row) -> Item:
    if row["kind"] == "link":
        url = row["url"]
        kind = files.kind_of_link(url)
        provider = files.provider_of(url)
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        viewer = None
    else:
        url = provider = None
        kind = files.kind_of_file(row["mime"], row["name"])
        host = ""
        viewer = files.viewer_of(row["mime"], row["name"])
    return Item(
        id=row["id"],
        kind=row["kind"],
        name=row["name"],
        type=kind,
        type_label=files.LABELS[kind],
        provider=provider,
        url=url,
        host=host,
        bytes=row["bytes"],
        mime=row["mime"],
        viewer=viewer,
        added_by_name=row["added_by_name"],
        added_at=row["added_at"],
        trashed_at=row["trashed_at"],
        target=attachments.target_of(row),
    )


def section_context(conn: sqlite3.Connection, target: Target) -> dict[str, Any]:
    """What `components/attachments.html` shows for a task or a project."""
    return {
        "target": target,
        "items": [item(r) for r in attachments.of(conn, target)],
        "trashed": [item(r) for r in attachments.of(conn, target, trashed=True)],
    }
