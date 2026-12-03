"""Custom fields (B11): one shared library of fields, the columns a project shows, and values.

A field has a name, one of eight types and its settings (JSON; a number's precision and unit).
Single and multi select fields have options, each a label, one of the twelve colours and a
fractional position; an option is archived rather than deleted, so a task holding it keeps it.

A project shows some library fields as columns (`project_field`, in order). Removing a column
leaves every value where it is, because a value belongs to the task, not to the project: a
field two of a task's projects both show has one value, seen in both. Values are stored one
column per type, as the schema says; a team, added in version 7, in `team_id` beside a person's
`user_id`. Multi select keeps one row per chosen option in `task_value_option`. Clearing a value
deletes its row(s), so "no value" is always "no row". A person or a team is kept by its id, so a
rename shows on every task that holds it.

Who may change a task's value is the editing rule's question (`cairn.db.editing`, `Action.TASK`:
a value is the task's content); the fields a task's pane shows are those of its homes the viewer
can see. Who may use a library field is `usable`: its creator, or anyone who can see a project
that shows it.
"""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from cairn.db import now, positions
from cairn.db.tasks import Invalid
from cairn.db.visibility import project_visible

TYPES = {
    "text": "Text",
    "number": "Number",
    "date": "Date",
    "datetime": "Date and time",
    "single_select": "Single select",
    "multi_select": "Multi select",
    "person": "Person",
    "team": "Team",
}
SELECTS = ("single_select", "multi_select")
PICKED = ("single_select", "multi_select", "person", "team")  # edited through a small popover

NAME_MAX = 60
LABEL_MAX = 60
TEXT_MAX = 1000
UNIT_MAX = 8
PRECISION_MAX = 6
OPTIONS_MAX = 100

# A list column's starting width, in px (`widths`). Dates, times, numbers and text have one
# by type. A column of labels is as wide as its widest label, between a floor (today's narrowest
# column, so its name and menu still fit) and a cap. A label's width is estimated, so no browser
# measures it: 8.5 px a capital or digit and 7.2 px any other character cover the 12 px pills and
# 13 px names measured, plus what the cell draws around the text (a pill's and its button's
# padding, with a little to spare; room for a multi select's "+N" pill; a person's avatar).
WIDTHS = {"text": 152, "number": 92, "date": 104, "datetime": 140}
LABEL_FLOOR, LABEL_CAP = 104, 240
CHROME = {"single_select": 26, "multi_select": 60, "team": 26, "person": 36}
_PREFIX_UNITS = ("$", "€", "£", "¥", "₹")  # currencies read before the number


@dataclass(frozen=True)
class Field:
    id: int
    name: str
    type: str
    settings: dict[str, Any]

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Field:
        return cls(row["id"], row["name"], row["type"], json.loads(row["settings"] or "{}"))

    @property
    def type_label(self) -> str:
        return TYPES[self.type]

    @property
    def picked(self) -> bool:
        return self.type in PICKED

    @property
    def precision(self) -> int:
        return int(self.settings.get("precision", 0))

    @property
    def unit(self) -> str:
        return str(self.settings.get("unit", ""))

    @property
    def unit_first(self) -> bool:
        return self.unit in _PREFIX_UNITS

    def number(self, value: float | None, *, grouped: bool = True) -> str:
        """A number at the field's precision: '1,234.50'; ungrouped for an input's value."""
        if value is None:
            return ""
        return f"{value:{',' if grouped else ''}.{self.precision}f}"


@dataclass
class Value:
    """One task's value for one field; which attribute is set depends on the field's type."""

    text: str | None = None
    number: float | None = None
    option: dict[str, Any] | None = None  # id, label, colour
    person: dict[str, Any] | None = None  # id, display_name, colour
    team: dict[str, Any] | None = None  # id, name, colour
    options: list[sqlite3.Row] = field(default_factory=list)  # multi select: id, label, colour

    @property
    def date(self) -> str | None:
        return self.text[:10] if self.text else None

    @property
    def time(self) -> str | None:
        return self.text[11:16] if self.text and len(self.text) > 10 else None


# The library ---------------------------------------------------------------------------------

_FIELD = "SELECT id, name, type, settings FROM field"


def clean_name(name: str | None, what: str = "A field") -> str:
    name = " ".join((name or "").split())
    if not name:
        raise Invalid(f"{what} needs a name.")
    if len(name) > NAME_MAX:
        raise Invalid(f"Names stop at {NAME_MAX} characters.")
    return name


def clean_settings(type_: str, data: dict[str, str]) -> dict[str, Any]:
    """A number's whole settings: its precision (0 to 6 places) and an optional short unit,
    left out when empty, which is how a number has none. Nothing for the other types."""
    if type_ != "number":
        return {}
    raw = str(data.get("precision", "") or "0").strip()
    if not raw.isdigit() or int(raw) > PRECISION_MAX:
        raise Invalid(f"Decimal places go from 0 to {PRECISION_MAX}.")
    unit = (data.get("unit") or "").strip()
    if len(unit) > UNIT_MAX:
        raise Invalid(f"Units stop at {UNIT_MAX} characters.")
    return {"precision": int(raw), **({"unit": unit} if unit else {})}


def create(
    conn: sqlite3.Connection,
    *,
    name: str,
    type: str,
    created_by: int,
    settings: dict[str, Any] | None = None,
) -> int:
    if type not in TYPES:
        raise Invalid("Pick a kind of field.")
    return conn.execute(
        "INSERT INTO field (name, type, settings, created_by) VALUES (?, ?, ?, ?) RETURNING id",
        (clean_name(name), type, json.dumps(settings or {}), created_by),
    ).fetchone()[0]


def get(conn: sqlite3.Connection, field_id: int) -> Field | None:
    row = conn.execute(_FIELD + " WHERE id = ? AND archived_at IS NULL", (field_id,)).fetchone()
    return Field.from_row(row) if row else None


# The library fields `:me` may use: ones they made, or ones a project they can see shows. A
# field made in a private project stays out of everyone else's library, so adding it to a
# public project can't publish it.
_USABLE = (
    "(f.created_by = :me OR EXISTS (SELECT 1 FROM project_field pf JOIN project p"
    f" ON p.id = pf.project_id WHERE pf.field_id = f.id AND {project_visible('p')}))"
)


def library(conn: sqlite3.Connection, user_id: int) -> list[Field]:
    """The fields in the shared library this person may use (`usable`), by name."""
    rows = conn.execute(
        "SELECT f.id, f.name, f.type, f.settings FROM field f"
        f" WHERE f.archived_at IS NULL AND {_USABLE} ORDER BY f.name COLLATE NOCASE, f.id",
        {"me": user_id},
    )
    return [Field.from_row(r) for r in rows]


def usable(conn: sqlite3.Connection, user_id: int, field_id: int) -> bool:
    """Whether this person may list or add the field: they made it, or a project they can see
    already shows it."""
    row = conn.execute(
        f"SELECT 1 FROM field f WHERE f.id = :field AND f.archived_at IS NULL AND {_USABLE}",
        {"me": user_id, "field": field_id},
    ).fetchone()
    return row is not None


def update(conn: sqlite3.Connection, field_id: int, *, name: str, settings: dict[str, Any]) -> None:
    """Rename a field and replace its settings; its type never changes."""
    conn.execute(
        "UPDATE field SET name = ?, settings = ? WHERE id = ?",
        (clean_name(name), json.dumps(settings), field_id),
    )


# Options -----------------------------------------------------------------------------------

_OPTION = "SELECT id, field_id, label, colour, position, archived_at FROM field_option"


def options(
    conn: sqlite3.Connection, field_id: int, *, archived: bool = False
) -> list[sqlite3.Row]:
    """A field's options in order; archived ones only when asked (the field's dialog)."""
    where = "" if archived else " AND archived_at IS NULL"
    return conn.execute(
        _OPTION + f" WHERE field_id = ?{where} ORDER BY position", (field_id,)
    ).fetchall()


def options_of(conn: sqlite3.Connection, field_ids: list[int]) -> dict[int, list[sqlite3.Row]]:
    """The live options of many fields in one query: {field: its options in order}, a field
    with none left out. A list of fields reads them all at once, not one query per field."""
    out: dict[int, list[sqlite3.Row]] = {}
    if not field_ids:
        return out
    rows = conn.execute(
        _OPTION + " WHERE field_id IN (SELECT value FROM json_each(?)) AND archived_at IS NULL"
        " ORDER BY field_id, position",
        (json.dumps(field_ids),),
    )
    for row in rows:
        out.setdefault(row["field_id"], []).append(row)
    return out


def option(conn: sqlite3.Connection, option_id: int) -> sqlite3.Row | None:
    return conn.execute(_OPTION + " WHERE id = ?", (option_id,)).fetchone()


def option_count(conn: sqlite3.Connection, field_id: int) -> int:
    return conn.execute(
        "SELECT count(*) FROM field_option WHERE field_id = ?", (field_id,)
    ).fetchone()[0]


def add_option(conn: sqlite3.Connection, field_id: int, label: str, colour: str) -> int:
    """A new option at the end of the field's list."""
    if option_count(conn, field_id) >= OPTIONS_MAX:
        raise Invalid(f"A field holds up to {OPTIONS_MAX} options.")
    last = conn.execute(
        "SELECT max(position) FROM field_option WHERE field_id = ?", (field_id,)
    ).fetchone()[0]
    return conn.execute(
        "INSERT INTO field_option (field_id, label, colour, position) VALUES (?, ?, ?, ?)"
        " RETURNING id",
        (field_id, clean_name(label, "An option"), colour, positions.between(last, None)),
    ).fetchone()[0]


def update_option(
    conn: sqlite3.Connection, option_id: int, *, label: str | None = None, colour: str | None = None
) -> None:
    if label is not None:
        conn.execute(
            "UPDATE field_option SET label = ? WHERE id = ?",
            (clean_name(label, "An option"), option_id),
        )
    if colour is not None:
        conn.execute("UPDATE field_option SET colour = ? WHERE id = ?", (colour, option_id))


def archive_option(conn: sqlite3.Connection, option_id: int, archived: bool = True) -> None:
    """Take an option out of the pickers (or put it back); tasks holding it keep it."""
    conn.execute(
        "UPDATE field_option SET archived_at = ? WHERE id = ?",
        (now() if archived else None, option_id),
    )


def move_option(conn: sqlite3.Connection, option_id: int, step: int) -> None:
    """Swap an option with its neighbour above (step -1) or below (+1)."""
    here = option(conn, option_id)
    order = [r["id"] for r in options(conn, here["field_id"], archived=True)]
    _swap(conn, "field_option", "id", order, option_id, step)


def _swap(
    conn: sqlite3.Connection, table: str, key: str, order: list[int], item: int, step: int, **where
) -> None:
    """Swap one row's position with its neighbour's in `order` (ids in position order)."""
    i = order.index(item)
    j = i + step
    if not 0 <= j < len(order):
        return
    extra = "".join(f" AND {k} = :{k}" for k in where)
    rows = conn.execute(
        f"SELECT {key}, position FROM {table} WHERE {key} IN (:a, :b){extra}",
        {"a": order[i], "b": order[j], **where},
    ).fetchall()
    pos = {r[0]: r[1] for r in rows}
    if pos[order[i]] == pos[order[j]]:  # equal positions can't swap: spread them first
        for n, other in enumerate(order, start=1):
            conn.execute(
                f"UPDATE {table} SET position = :p WHERE {key} = :id{extra}",
                {"p": float(n), "id": other, **where},
            )
        pos = {order[i]: float(i + 1), order[j]: float(j + 1)}
    for a, b in ((order[i], order[j]), (order[j], order[i])):
        conn.execute(
            f"UPDATE {table} SET position = :p WHERE {key} = :id{extra}",
            {"p": pos[b], "id": a, **where},
        )


# A project's columns -----------------------------------------------------------------------


def columns(conn: sqlite3.Connection, project_id: int) -> list[Field]:
    """The fields a project shows as columns, in order."""
    rows = conn.execute(
        "SELECT f.id, f.name, f.type, f.settings FROM project_field pf"
        " JOIN field f ON f.id = pf.field_id"
        " WHERE pf.project_id = ? AND f.archived_at IS NULL ORDER BY pf.position",
        (project_id,),
    )
    return [Field.from_row(r) for r in rows]


def widths(conn: sqlite3.Connection, shown: list[Field]) -> dict[int, int]:
    """Each column's starting width in px, by field id (see `WIDTHS`). A column of labels
    counts every label it can hold: a select's options, archived ones too, since a task keeps
    one; every team; every person's first name, which is what a row shows. One statement per
    kind of label the columns hold, however many columns."""
    selects = [f.id for f in shown if f.type in SELECTS]
    kinds = {f.type for f in shown}
    labels: dict[int | str, list[str]] = {}  # by a select's field id, or "team" / "person"
    if selects:
        rows = conn.execute(
            "SELECT field_id, label FROM field_option"
            " WHERE field_id IN (SELECT value FROM json_each(?))",
            (json.dumps(selects),),
        )
        for field_id, label in rows:
            labels.setdefault(field_id, []).append(label)
    if "team" in kinds:
        labels["team"] = [name for (name,) in conn.execute("SELECT name FROM team")]
    if "person" in kinds:
        people = conn.execute("SELECT display_name FROM user")
        labels["person"] = [name.split()[0] for (name,) in people if name.strip()]

    def width(f: Field) -> int:
        if f.type in WIDTHS:
            return WIDTHS[f.type]
        held = labels.get(f.id if f.type in SELECTS else f.type, [])
        widest = max((_label_px(label) for label in held), default=0)
        return min(max(CHROME[f.type] + widest, LABEL_FLOOR), LABEL_CAP)

    return {f.id: width(f) for f in shown}


def _label_px(label: str) -> int:
    return math.ceil(sum(8.5 if c.isupper() or c.isdigit() else 7.2 for c in label))


def add_column(conn: sqlite3.Connection, project_id: int, field_id: int) -> bool:
    """Show a field as the project's last column; False if it already does."""
    last = conn.execute(
        "SELECT max(position) FROM project_field WHERE project_id = ?", (project_id,)
    ).fetchone()[0]
    return bool(
        conn.execute(
            "INSERT INTO project_field (project_id, field_id, position) VALUES (?, ?, ?)"
            " ON CONFLICT DO NOTHING",
            (project_id, field_id, positions.between(last, None)),
        ).rowcount
    )


def remove_column(conn: sqlite3.Connection, project_id: int, field_id: int) -> None:
    """Stop showing a field in a project. Every value stays with its task."""
    conn.execute(
        "DELETE FROM project_field WHERE project_id = ? AND field_id = ?", (project_id, field_id)
    )


def move_column(conn: sqlite3.Connection, project_id: int, field_id: int, step: int) -> None:
    """Swap a column with its neighbour to the left (step -1) or right (+1)."""
    order = [
        r[0]
        for r in conn.execute(
            "SELECT field_id FROM project_field WHERE project_id = ? ORDER BY position",
            (project_id,),
        )
    ]
    if field_id in order:
        _swap(conn, "project_field", "field_id", order, field_id, step, project_id=project_id)


def of_task(
    conn: sqlite3.Connection, user_id: int, task_id: int, *, first: int | None = None
) -> list[Field]:
    """The fields a task's pane shows: the columns of every home the viewer can see, once each.

    The project `first` (the list beside the pane) leads; then the homes in the order their
    chips show, each in its column order.
    """
    rows = conn.execute(
        "SELECT f.id, f.name, f.type, f.settings FROM task_home h"
        " JOIN project p ON p.id = h.project_id"
        " JOIN project_field pf ON pf.project_id = p.id"
        " JOIN field f ON f.id = pf.field_id"
        f" WHERE h.task_id = :task AND {project_visible('p')} AND f.archived_at IS NULL"
        " ORDER BY p.id IS NOT :first, p.archived_at IS NOT NULL, p.id, pf.position",
        {"task": task_id, "me": user_id, "first": first},
    )
    seen: dict[int, Field] = {}
    for row in rows:
        seen.setdefault(row["id"], Field.from_row(row))
    return list(seen.values())


# Values ------------------------------------------------------------------------------------


# A list's values in two set queries, whatever its length: each walks its table's primary
# key (task, field, …) for every task in the set. `tests/test_fields.py` checks the plans.
VALUES_QUERY = """
SELECT v.task_id, v.field_id, v.value_text, v.value_number,
       o.id AS option_id, o.label, o.colour,
       u.id AS user_id, u.display_name, u.colour AS user_colour,
       tm.id AS team_id, tm.name AS team_name, tm.colour AS team_colour
  FROM task_value v
  LEFT JOIN field_option o ON o.id = v.option_id
  LEFT JOIN user u ON u.id = v.user_id
  LEFT JOIN team tm ON tm.id = v.team_id
 WHERE v.task_id IN (SELECT value FROM json_each(:tasks))
   AND v.field_id IN (SELECT value FROM json_each(:fields))
"""
CHOSEN_QUERY = """
SELECT c.task_id, c.field_id, o.id, o.label, o.colour
  FROM task_value_option c
  JOIN field_option o ON o.id = c.option_id
 WHERE c.task_id IN (SELECT value FROM json_each(:tasks))
   AND c.field_id IN (SELECT value FROM json_each(:fields))
 ORDER BY c.task_id, c.field_id, o.position
"""


def values_of(
    conn: sqlite3.Connection, task_ids: list[int], field_ids: list[int]
) -> dict[int, dict[int, Value]]:
    """Every value of these fields on these tasks: {task: {field: Value}}, tasks with none left
    out."""
    out: dict[int, dict[int, Value]] = {}
    if not task_ids or not field_ids:
        return out
    params = {"tasks": json.dumps(task_ids), "fields": json.dumps(field_ids)}
    for r in conn.execute(VALUES_QUERY, params):
        out.setdefault(r["task_id"], {})[r["field_id"]] = Value(
            text=r["value_text"],
            number=r["value_number"],
            option=_look(r["option_id"], r["label"], r["colour"]) if r["option_id"] else None,
            person=_person(r) if r["user_id"] else None,
            team=_team(r) if r["team_id"] else None,
        )
    for r in conn.execute(CHOSEN_QUERY, params):
        value = out.setdefault(r["task_id"], {}).setdefault(r["field_id"], Value())
        value.options.append(r)
    return out


def value(conn: sqlite3.Connection, task_id: int, field_id: int) -> Value | None:
    return values_of(conn, [task_id], [field_id]).get(task_id, {}).get(field_id)


def _look(option_id: int, label: str, colour: str) -> dict[str, Any]:
    return {"id": option_id, "label": label, "colour": colour}


def _person(r: sqlite3.Row) -> dict[str, Any]:
    return {"id": r["user_id"], "display_name": r["display_name"], "colour": r["user_colour"]}


def _team(r: sqlite3.Row) -> dict[str, Any]:
    return {"id": r["team_id"], "name": r["team_name"], "colour": r["team_colour"]}


def set_value(conn: sqlite3.Connection, task_id: int, fld: Field, raw: str | None) -> None:
    """Set (or, when blank, clear) a task's value for a field, checked for its type.

    A multi select takes its option ids comma-separated and replaces the whole set; the list
    toggles one at a time through `toggle_option`.
    """
    raw = (raw or "").strip()
    if fld.type == "multi_select":
        ids = [_option_id(conn, fld, part) for part in raw.split(",") if part.strip()]
        conn.execute(
            "DELETE FROM task_value_option WHERE task_id = ? AND field_id = ?", (task_id, fld.id)
        )
        conn.executemany(
            "INSERT INTO task_value_option (task_id, field_id, option_id) VALUES (?, ?, ?)"
            " ON CONFLICT DO NOTHING",
            [(task_id, fld.id, option_id) for option_id in ids],
        )
        _touch(conn, task_id)
        return
    stored = _clean(conn, fld, raw) if raw else None
    if stored is None:
        conn.execute("DELETE FROM task_value WHERE task_id = ? AND field_id = ?", (task_id, fld.id))
    else:
        row = {
            "value_text": None,
            "value_number": None,
            "option_id": None,
            "user_id": None,
            "team_id": None,
        }
        row.update(stored)
        conn.execute(
            "INSERT INTO task_value (task_id, field_id, value_text, value_number, option_id,"
            " user_id, team_id) VALUES (:task, :field, :value_text, :value_number, :option_id,"
            " :user_id, :team_id)"
            " ON CONFLICT (task_id, field_id) DO UPDATE SET value_text = excluded.value_text,"
            " value_number = excluded.value_number, option_id = excluded.option_id,"
            " user_id = excluded.user_id, team_id = excluded.team_id",
            {"task": task_id, "field": fld.id, **row},
        )
    _touch(conn, task_id)


def toggle_option(conn: sqlite3.Connection, task_id: int, fld: Field, option_id: str) -> bool:
    """Add an option to a multi select value, or take it off; True when it is now on.

    An archived option can be taken off but not put on.
    """
    if fld.type != "multi_select":
        raise Invalid("Only a multi select toggles.")
    wanted = parse_id(str(option_id or "").strip())
    found = option(conn, wanted) if wanted is not None else None
    if found is None or found["field_id"] != fld.id:
        raise Invalid("That isn't one of this field's options.")
    removed = conn.execute(
        "DELETE FROM task_value_option WHERE task_id = ? AND field_id = ? AND option_id = ?",
        (task_id, fld.id, found["id"]),
    ).rowcount
    if not removed:
        if found["archived_at"]:
            raise Invalid("That option is archived.")
        conn.execute(
            "INSERT INTO task_value_option (task_id, field_id, option_id) VALUES (?, ?, ?)",
            (task_id, fld.id, found["id"]),
        )
    _touch(conn, task_id)
    return not removed


def _touch(conn: sqlite3.Connection, task_id: int) -> None:
    conn.execute("UPDATE task SET updated_at = ? WHERE id = ?", (now(), task_id))


def _option_id(conn: sqlite3.Connection, fld: Field, raw: str) -> int:
    """An active option of this field, by id, or a gentle refusal."""
    option_id = parse_id(raw.strip())
    found = option(conn, option_id) if option_id is not None else None
    if found is None or found["field_id"] != fld.id or found["archived_at"]:
        raise Invalid("That isn't one of this field's options.")
    return found["id"]


def _clean(conn: sqlite3.Connection, fld: Field, raw: str) -> dict[str, Any]:
    """The column to store a non-blank value in, by type, or a gentle refusal."""
    match fld.type:
        case "text":
            text = " ".join(raw.split())
            if len(text) > TEXT_MAX:
                raise Invalid(f"Text stops at {TEXT_MAX} characters.")
            return {"value_text": text}
        case "number":
            return {"value_number": parse_number(raw, fld.unit)}
        case "date":
            try:
                return {"value_text": date.fromisoformat(raw).isoformat()}
            except ValueError:
                raise Invalid("That isn't a date.") from None
        case "datetime":
            try:
                moment = datetime.fromisoformat(raw.replace(" ", "T"))
            except ValueError:
                raise Invalid("That isn't a date and time.") from None
            if moment.tzinfo is not None:
                raise Invalid("A date and time here is wall-clock, with no time zone.")
            return {"value_text": moment.strftime("%Y-%m-%dT%H:%M")}
        case "single_select":
            return {"option_id": _option_id(conn, fld, raw)}
        case "person":
            row = conn.execute(
                "SELECT id FROM user WHERE id = ? AND disabled = 0", (parse_id(raw),)
            ).fetchone()
            if row is None:
                raise Invalid("That person isn't here.")
            return {"user_id": row["id"]}
        case "team":
            # Every team counts: teams are never archived or deleted.
            found = conn.execute("SELECT id FROM team WHERE id = ?", (parse_id(raw),)).fetchone()
            if found is None:
                raise Invalid("That team isn't here.")
            return {"team_id": found["id"]}
    raise Invalid("That field can't hold a value.")


ID_MAX = 2**63 - 1  # SQLite's largest integer


def parse_id(raw: str) -> int | None:
    """The row id some text names, or None when it can name none, so a caller refuses it as it
    refuses an id no row has: ASCII digits only ("²" passes `isdigit` but not `int`), leading
    zeros allowed, up to SQLite's largest integer. The length is checked before `int()`, which
    raises on more than 4300 digits, an error no route catches."""
    if not (raw.isascii() and raw.isdigit()):
        return None
    digits = raw.lstrip("0") or "0"
    if len(digits) > len(str(ID_MAX)):
        return None
    number = int(digits)
    return number if number <= ID_MAX else None


def parse_number(raw: str, unit: str = "") -> float:
    """'1,234.5', ' 12 h', '$40' → a float; anything else is refused gently."""
    text = raw.strip()
    if unit:
        text = text.removeprefix(unit).removesuffix(unit)
    text = text.replace(",", "").replace("_", "").strip()
    try:
        number = float(text)
    except ValueError:
        raise Invalid("That isn't a number.") from None
    if not math.isfinite(number):
        raise Invalid("That isn't a number.")
    return number
