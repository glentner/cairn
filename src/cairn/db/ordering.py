"""The order a project's list is drawn in: the manual order, or one sort.

A sort is one string everywhere: `manual`, or `<key>:asc` / `<key>:desc`, the keys `due`,
`title`, `assignee`, `team`, `start`, `created`, `completed`, and `field:<id>` for one of the
project's field columns. A request may leave the direction off (`due` is `due:asc`); the store
(`cairn.db.views`), the activity log, the web's buttons, `/api/v1` and the MCP all use the
canonical form.

Sorting is a stable Python sort over the rows the list query already returns, in their manual
order: rows with a value are sorted by it (ascending, or with `reverse=True`, which is stable
too), and rows with none follow in their manual order, both ways. Ties keep the manual order,
and sorting the flat rows before grouping them by section keeps sections in their own order
with no task leaving its own; the list query, its index and its order stay as they are.

Which sort a person sees is `current`'s answer, and nothing else turns a stored value into one,
so the list, a row redrawn on its own and the API can't disagree.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from cairn.db import fields, views
from cairn.db.fields import Field, Value
from cairn.db.tasks import Invalid

KEYS = ("due", "title", "assignee", "team", "start", "created", "completed")
DIRECTIONS = ("asc", "desc")
MANUAL = "manual"


@dataclass(frozen=True)
class Sort:
    key: str  # "manual", one of KEYS, or "field:<id>"
    direction: str = "asc"

    MANUAL: ClassVar[Sort]

    def __str__(self) -> str:
        return MANUAL if self.manual else f"{self.key}:{self.direction}"

    @property
    def manual(self) -> bool:
        return self.key == MANUAL

    @property
    def field_id(self) -> int | None:
        return int(self.key[6:]) if self.key.startswith("field:") else None


Sort.MANUAL = Sort(MANUAL)


def _sorts(columns: Sequence[Field]) -> set[str]:
    """Every key this list sorts by: the built-in ones and its live field columns."""
    return {*KEYS, *(f"field:{f.id}" for f in columns)}


def _read(text: Any, columns: Sequence[Field]) -> Sort | None:
    if text == MANUAL:
        return Sort.MANUAL
    if not isinstance(text, str):
        return None
    key, direction = text, "asc"
    head, colon, tail = text.rpartition(":")
    if colon and tail in DIRECTIONS:
        key, direction = head, tail
    return Sort(key, direction) if key in _sorts(columns) else None


def parse(text: str, columns: Sequence[Field]) -> Sort:
    """A requested sort, or a refusal whose words come from the request alone, so a field
    elsewhere (another project's, a hidden one, an archived one) reads like one that never
    existed."""
    sort = _read(text, columns)
    if sort is None:
        raise Invalid(f"sort: \"{text}\" isn't one of this list's sorts.")
    return sort


def resolve(stored: Any, columns: Sequence[Field]) -> Sort | None:
    """A stored sort, or None when it is no longer one of the list's sorts (its field is no
    longer a column). Nothing is written: the row stays, and showing the column again brings
    the sort back."""
    return _read(stored, columns)


def current(
    conn: sqlite3.Connection, project_id: int, user_id: int, columns: Sequence[Field]
) -> tuple[Sort, bool]:
    """The sort a person sees, and whether they have a sort setting of their own.

    Their own sort if the list can still use it, else the project's default if it can, else
    the manual order.
    """
    view = views.effective(conn, project_id, user_id)
    own = "sort" in view.own
    sort = resolve(view.values.get("sort"), columns)
    if sort is None and own:
        sort = resolve(views.default(conn, project_id, "sort"), columns)
    return sort or Sort.MANUAL, own


def ordered(
    conn: sqlite3.Connection,
    rows: Sequence[sqlite3.Row],
    sort: Sort,
    columns: Sequence[Field],
    values: dict[int, dict[int, Value]] | None = None,
) -> list[sqlite3.Row]:
    """Rows shaped like the list's (or a task's), in manual order, sorted.

    `values` are the rows' field values as `fields.values_of` gives them, when the caller has
    them already; otherwise a field sort reads its one field's.
    """
    if sort.manual:
        return list(rows)
    key = _key(conn, rows, sort, columns, values)
    keyed = [(key(row), row) for row in rows]
    valued = [pair for pair in keyed if pair[0] is not None]
    valued.sort(key=lambda pair: pair[0], reverse=sort.direction == "desc")
    return [row for _, row in valued] + [row for value, row in keyed if value is None]


def _folded(text: str | None) -> str | None:
    return text.casefold() if text else None


def _key(
    conn: sqlite3.Connection,
    rows: Sequence[sqlite3.Row],
    sort: Sort,
    columns: Sequence[Field],
    values: dict[int, dict[int, Value]] | None,
) -> Callable[[sqlite3.Row], Any]:
    """What a row is compared by under this sort; None for a row with no value."""
    match sort.key:
        case "due":
            # By date; on one date, timed tasks by time before the untimed ones (My Tasks).
            return lambda r: (
                (r["due_date"], r["due_time"] is None, r["due_time"] or "")
                if r["due_date"]
                else None
            )
        case "title":
            return lambda r: _folded(r["title"])
        case "assignee":
            return lambda r: _folded(r["assignee_name"])
        case "team":
            return lambda r: _folded(r["team_name"])
        case "start":
            return lambda r: r["start_date"]
        case "created":
            return lambda r: r["created_at"]
        case "completed":
            return lambda r: r["completed_at"]
    fld = next(f for f in columns if f.id == sort.field_id)
    if values is None:
        values = fields.values_of(conn, [r["id"] for r in rows], [fld.id])
    of_field = _field_key(conn, fld)
    return lambda r: of_field(values.get(r["id"], {}).get(fld.id))


def _field_key(conn: sqlite3.Connection, fld: Field) -> Callable[[Value | None], Any]:
    """A field value's sort key by the field's type. Every type needs a case here."""
    match fld.type:
        case "text":
            return lambda v: _folded(v.text) if v else None
        case "number":
            return lambda v: v.number if v else None
        case "date" | "datetime":
            return lambda v: v.text if v else None  # ISO text sorts chronologically
        case "person":
            return lambda v: _folded(v.person["display_name"]) if v and v.person else None
        case "single_select" | "multi_select":
            # An option's place in the field's order, archived options included; a multi select
            # by its earliest chosen option, then the next (so {A} comes before {A, B}).
            place = {o["id"]: i for i, o in enumerate(fields.options(conn, fld.id, archived=True))}
            if fld.type == "single_select":
                return lambda v: place[v.option["id"]] if v and v.option else None
            return lambda v: (
                (tuple(sorted(place[o["id"]] for o in v.options)) or None) if v else None
            )
    raise ValueError(f"no sort order for a {fld.type} field")
