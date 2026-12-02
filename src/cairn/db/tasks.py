"""Tasks, and the homes that put them in projects.

A task lives in one or more projects (B7): each `task_home` row places it in a project, in a
section of that project (or none), at a fractional position. A task always has at least one
home, because visibility is decided by homes alone.

Subtasks are tasks with a `parent_id`. They carry a copy of their parent's homes, made at
creation and kept in step whenever the parent gains or loses a home, so the one visibility rule
covers them too. A project's list draws its top-level tasks, and under each task a person has
opened (`cairn.db.views`' `expanded`) its subtasks, walked down in one statement (`beneath`);
the detail pane lists them too.

People (B10) are listed on a task as `involved` or `interested` in `task_person`. My Tasks is
the tasks assigned to someone or owned by a team they're in (B9), as far as they can see.

Deleting is soft: `deleted_at` sends a task to the trash, with its live subtasks (each
recording the task it went with, `trashed_with`), and `restore()` brings back the task and
exactly those.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterable
from datetime import date
from typing import Any

from cairn.db import now, positions
from cairn.db.visibility import TASK_VISIBLE

TITLE_MAX = 500

# What a list row shows, and what it sorts by (`cairn.db.ordering`); the subtask counts use the
# `task_parent` index.
_ROW_COLUMNS = """
SELECT t.id, t.title, t.assignee_id, t.due_date, t.due_time, t.completed_at, t.parent_id,
       t.start_date, t.created_at,
       u.display_name AS assignee_name, u.colour AS assignee_colour,
       t.team_id, tm.name AS team_name, tm.colour AS team_colour,
       (SELECT count(*) FROM task s WHERE s.parent_id = t.id AND s.deleted_at IS NULL)
           AS subtask_count,
       (SELECT count(*) FROM task s WHERE s.parent_id = t.id AND s.deleted_at IS NULL
           AND s.completed_at IS NOT NULL) AS subtask_done,
       (SELECT count(*) FROM attachment a WHERE a.task_id = t.id AND a.trashed_at IS NULL)
           AS attachment_count
"""

# The list view's one query. It walks `task_home_project` (project_id, section_id, position)
# for one project, so the rows come out grouped by section and in order with no sort step,
# then looks each task and assignee up by primary key.
# `tests/test_projects.py` runs EXPLAIN QUERY PLAN on it and fails on a full scan.
LIST_QUERY = (
    _ROW_COLUMNS
    + """     , h.section_id, h.position
  FROM task_home h
  JOIN task t ON t.id = h.task_id
  LEFT JOIN user u ON u.id = t.assignee_id
  LEFT JOIN team tm ON tm.id = t.team_id
 WHERE h.project_id = :project
   AND t.parent_id IS NULL
   AND t.deleted_at IS NULL
   AND (:completed OR t.completed_at IS NULL)
 ORDER BY h.section_id, h.position
"""
)


# The subtask rows under a list's open rows, every level in one statement: from the drawn,
# open top-level rows (`:roots`), down through open ids only (`:expanded`), keeping subtasks
# that are live, shown by "Show completed" and homed in the project. A completed subtask isn't
# walked while it is hidden, so what is under it hides with it. The rows are looked up as
# `t.id IN (SELECT id FROM kid)`: written as a join to `kid`, SQLite chose a full scan of
# `task`. `tests/test_projects.py` runs EXPLAIN QUERY PLAN on it and fails on a scan.
BENEATH = (
    """
WITH RECURSIVE
opened(id) AS (SELECT value FROM json_each(:expanded)),
kid(id) AS (
    SELECT s.id FROM task s
     WHERE s.parent_id IN (SELECT value FROM json_each(:roots))
       AND s.deleted_at IS NULL AND (:completed OR s.completed_at IS NULL)
       AND EXISTS (SELECT 1 FROM task_home h WHERE h.task_id = s.id AND h.project_id = :project)
    UNION
    SELECT s.id FROM kid JOIN task s ON s.parent_id = kid.id
     WHERE kid.id IN (SELECT id FROM opened)
       AND s.deleted_at IS NULL AND (:completed OR s.completed_at IS NULL)
       AND EXISTS (SELECT 1 FROM task_home h WHERE h.task_id = s.id AND h.project_id = :project)
)
"""
    + _ROW_COLUMNS
    + """  FROM task t
  LEFT JOIN user u ON u.id = t.assignee_id
  LEFT JOIN team tm ON tm.id = t.team_id
 WHERE t.id IN (SELECT id FROM kid)
"""
)


def _my_tasks_query(*, completed: bool) -> str:
    """My Tasks (B9): assigned to `:me`, or owned by a team `:me` is in, and visible to `:me`.

    The two ways in are two index searches: on `task_assignee`, and through `team_member_user`
    on `task_team`. For open tasks the WHERE matches the partial `…_open` indexes exactly, so
    the planner may take those instead, by its statistics. UNION ALL needs no merge in id
    order; the team half skips tasks assigned to `:me`, which the first half already has.
    Each candidate is looked up by primary key and checked by the visibility rule.
    `tests/test_teams.py` runs EXPLAIN QUERY PLAN on both and fails on a scan of `task`.
    """
    live = "{a}.deleted_at IS NULL" + ("" if completed else " AND {a}.completed_at IS NULL")
    return (
        f"""
WITH mine(id) AS (
    SELECT a.id FROM task a WHERE a.assignee_id = :me AND {live.format(a="a")}
    UNION ALL
    SELECT k.id FROM team_member m JOIN task k ON k.team_id = m.team_id
     WHERE m.user_id = :me AND k.assignee_id IS NOT :me AND {live.format(a="k")}
)
"""
        + _ROW_COLUMNS
        + f"""     , pt.title AS parent_title
  FROM mine
  JOIN task t ON t.id = mine.id
  LEFT JOIN user u ON u.id = t.assignee_id
  LEFT JOIN team tm ON tm.id = t.team_id
  LEFT JOIN task pt ON pt.id = t.parent_id
 WHERE {TASK_VISIBLE}
 ORDER BY t.completed_at IS NOT NULL, t.due_date IS NULL, t.due_date, t.due_time IS NULL,
          t.due_time, t.id
"""
    )


MY_TASKS_OPEN = _my_tasks_query(completed=False)
MY_TASKS_ALL = _my_tasks_query(completed=True)

# Whether one task is among `:me`'s in My Tasks: the same two ways in and the same visibility
# rule, by primary key. Done, it still counts: a row ticked on the page stays drawn until the
# page reloads.
IS_MINE = f"""
SELECT 1 FROM task t
 WHERE t.id = :task
   AND (t.assignee_id = :me
        OR t.team_id IN (SELECT m.team_id FROM team_member m WHERE m.user_id = :me))
   AND {TASK_VISIBLE}
"""


def _open_tasks(where: str) -> str:
    """The open tasks `where` picks that `:me` can see, soonest due first: a team's page and a
    person's. With `where` on `team_id` or `assignee_id`, the WHERE matches the partial
    `task_team_open` or `task_assignee_open` index (the column, due_date), which also gives the
    order; the tests run EXPLAIN QUERY PLAN on both and fail on a scan of `task`."""
    return (
        _ROW_COLUMNS
        + f"""     , pt.title AS parent_title
  FROM task t
  LEFT JOIN user u ON u.id = t.assignee_id
  LEFT JOIN team tm ON tm.id = t.team_id
  LEFT JOIN task pt ON pt.id = t.parent_id
 WHERE {where} AND t.deleted_at IS NULL AND t.completed_at IS NULL
   AND {TASK_VISIBLE}
 ORDER BY t.due_date IS NULL, t.due_date, t.due_time IS NULL, t.due_time, t.id
"""
    )


TEAM_TASKS = _open_tasks("t.team_id = :team")
ASSIGNED_TASKS = _open_tasks("t.assignee_id = :person")

_DETAIL = """
SELECT t.*, u.display_name AS assignee_name, u.colour AS assignee_colour,
       tm.name AS team_name, tm.colour AS team_colour, c.display_name AS creator_name
  FROM task t
  LEFT JOIN user u ON u.id = t.assignee_id
  LEFT JOIN team tm ON tm.id = t.team_id
  JOIN user c ON c.id = t.created_by
"""


class Invalid(ValueError):
    """A change a person asked for that can't be stored; the message is for them."""


def for_project(
    conn: sqlite3.Connection, project_id: int, *, completed: bool = False
) -> list[sqlite3.Row]:
    """A project's top-level tasks, grouped by section id (None first) and in position order."""
    return conn.execute(LIST_QUERY, {"project": project_id, "completed": int(completed)}).fetchall()


def beneath(
    conn: sqlite3.Connection,
    project_id: int,
    roots: Iterable[int],
    expanded: Iterable[int],
    *,
    completed: bool = False,
) -> list[sqlite3.Row]:
    """The subtask rows a project's list draws under its open rows, at every level, in no
    particular order (the list orders them). `roots` are the drawn top-level rows that are
    open, `expanded` every id the person has open. Nothing is read when no row is open."""
    roots = sorted(set(roots))
    if not roots:
        return []
    params = {
        "project": project_id,
        "roots": json.dumps(roots),
        "expanded": json.dumps(sorted(set(expanded))),
        "completed": int(completed),
    }
    return conn.execute(BENEATH, params).fetchall()


def ancestors(conn: sqlite3.Connection, task_id: int) -> list[int]:
    """The tasks above a task, its parent first, up to the top-level one; empty for a
    top-level task."""
    rows = conn.execute(
        "WITH RECURSIVE up(id, depth) AS ("
        "  SELECT parent_id, 1 FROM task WHERE id = ? AND parent_id IS NOT NULL"
        "  UNION SELECT t.parent_id, up.depth + 1 FROM task t JOIN up ON t.id = up.id"
        "   WHERE t.parent_id IS NOT NULL"
        ") SELECT id FROM up ORDER BY depth",
        (task_id,),
    )
    return [r[0] for r in rows]


def mine(conn: sqlite3.Connection, user_id: int, *, completed: bool = False) -> list[sqlite3.Row]:
    """My Tasks: open ones first, by due date (undated last); completed ones only if asked."""
    query = MY_TASKS_ALL if completed else MY_TASKS_OPEN
    return conn.execute(query, {"me": user_id}).fetchall()


def is_mine(conn: sqlite3.Connection, user_id: int, task_id: int) -> bool:
    """Whether My Tasks lists `task_id` for `user_id` (`IS_MINE`)."""
    return conn.execute(IS_MINE, {"me": user_id, "task": task_id}).fetchone() is not None


def for_team(conn: sqlite3.Connection, user_id: int, team_id: int) -> list[sqlite3.Row]:
    """A team's open tasks, as far as `user_id` can see them (B8), soonest due first."""
    return conn.execute(TEAM_TASKS, {"team": team_id, "me": user_id}).fetchall()


def for_assignee(conn: sqlite3.Connection, user_id: int, person_id: int) -> list[sqlite3.Row]:
    """The open tasks assigned to `person_id`, as far as `user_id` can see them, soonest due
    first."""
    return conn.execute(ASSIGNED_TASKS, {"person": person_id, "me": user_id}).fetchall()


def row(conn: sqlite3.Connection, task_id: int) -> sqlite3.Row | None:
    """One task shaped like a list row, to redraw a row after an edit."""
    return conn.execute(
        _ROW_COLUMNS
        + " FROM task t LEFT JOIN user u ON u.id = t.assignee_id"
        + " LEFT JOIN team tm ON tm.id = t.team_id WHERE t.id = ?",
        (task_id,),
    ).fetchone()


def get(conn: sqlite3.Connection, task_id: int) -> sqlite3.Row | None:
    return conn.execute(_DETAIL + " WHERE t.id = ?", (task_id,)).fetchone()


def get_many(conn: sqlite3.Connection, task_ids: list[int]) -> dict[int, sqlite3.Row]:
    """`get` for many tasks in one query, keyed by task id (the API's lists)."""
    rows = conn.execute(
        _DETAIL + " WHERE t.id IN (SELECT value FROM json_each(?))", (json.dumps(task_ids),)
    )
    return {r["id"]: r for r in rows}


def subtasks(conn: sqlite3.Connection, task_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        _DETAIL + " WHERE t.parent_id = ? AND t.deleted_at IS NULL ORDER BY t.id", (task_id,)
    ).fetchall()


def home(conn: sqlite3.Connection, task_id: int, project_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT task_id, project_id, section_id, position FROM task_home"
        " WHERE task_id = ? AND project_id = ?",
        (task_id, project_id),
    ).fetchone()


def clean_title(title: str) -> str:
    title = " ".join((title or "").split())
    if not title:
        raise Invalid("A task needs a title.")
    if len(title) > TITLE_MAX:
        raise Invalid(f"Titles stop at {TITLE_MAX} characters.")
    return title


def create(
    conn: sqlite3.Connection,
    *,
    title: str,
    created_by: int,
    project_id: int | None = None,
    section_id: int | None = None,
    parent_id: int | None = None,
) -> int:
    """A new task at the end of a project's section, or a subtask in its parent's homes."""
    task_id = conn.execute(
        "INSERT INTO task (title, created_by, parent_id) VALUES (?, ?, ?) RETURNING id",
        (clean_title(title), created_by, parent_id),
    ).fetchone()[0]
    if parent_id is not None:
        homes = conn.execute(
            "SELECT project_id, section_id FROM task_home WHERE task_id = ?", (parent_id,)
        ).fetchall()
    else:
        homes = [{"project_id": project_id, "section_id": section_id}]
    if not homes or homes[0]["project_id"] is None:
        raise Invalid("A task needs a project.")
    for h in homes:
        add_home(conn, task_id, h["project_id"], h["section_id"])
    return task_id


def add_home(
    conn: sqlite3.Connection, task_id: int, project_id: int, section_id: int | None = None
) -> bool:
    """Put a task at the end of a section of another project (B7), and its subtasks with it.

    Already there: no change, and False.
    """
    added = conn.execute(
        "INSERT INTO task_home (task_id, project_id, section_id, position) VALUES (?, ?, ?, ?)"
        " ON CONFLICT DO NOTHING",
        (task_id, project_id, section_id, _end_of(conn, project_id, section_id)),
    ).rowcount
    for sub in descendants(conn, task_id):
        conn.execute(
            "INSERT INTO task_home (task_id, project_id, section_id, position) VALUES (?, ?, ?, ?)"
            " ON CONFLICT DO NOTHING",
            (sub, project_id, section_id, _end_of(conn, project_id, section_id)),
        )
    return bool(added)


def remove_home(conn: sqlite3.Connection, task_id: int, project_id: int) -> bool:
    """Take a task, and its subtasks, out of a project, unless that is its last home.

    True if it was removed. A subtask never loses its own last home this way either.
    """
    if home_count(conn, task_id) <= 1:
        return False
    conn.execute(
        "DELETE FROM task_home WHERE task_id = ? AND project_id = ?", (task_id, project_id)
    )
    for sub in descendants(conn, task_id):
        if home_count(conn, sub) > 1:
            conn.execute(
                "DELETE FROM task_home WHERE task_id = ? AND project_id = ?", (sub, project_id)
            )
    return True


def home_count(conn: sqlite3.Connection, task_id: int) -> int:
    return conn.execute("SELECT count(*) FROM task_home WHERE task_id = ?", (task_id,)).fetchone()[
        0
    ]


def descendants(conn: sqlite3.Connection, task_id: int) -> list[int]:
    """Every subtask under a task, at any depth (trashed ones too: they keep their homes)."""
    rows = conn.execute(
        "WITH RECURSIVE d(id) AS ("
        "  SELECT id FROM task WHERE parent_id = ?"
        "  UNION SELECT t.id FROM task t JOIN d ON t.parent_id = d.id"
        ") SELECT id FROM d",
        (task_id,),
    )
    return [r[0] for r in rows]


# People on a task (B10) -------------------------------------------------------------------

ROLES = ("involved", "interested")


def people(conn: sqlite3.Connection, task_id: int) -> list[sqlite3.Row]:
    """The people listed on a task, involved first, each with their look."""
    return conn.execute(
        "SELECT p.user_id AS id, p.role, u.display_name, u.colour FROM task_person p"
        " JOIN user u ON u.id = p.user_id WHERE p.task_id = ?"
        " ORDER BY p.role = 'interested', u.display_name COLLATE NOCASE",
        (task_id,),
    ).fetchall()


def set_person(conn: sqlite3.Connection, task_id: int, user_id: int, role: str) -> None:
    """List someone on a task, or switch their role; only active people can be added."""
    if role not in ROLES:
        raise Invalid("Involved or interested?")
    if not conn.execute("SELECT 1 FROM user WHERE id = ? AND disabled = 0", (user_id,)).fetchone():
        raise Invalid("That person isn't here.")
    conn.execute(
        "INSERT INTO task_person (task_id, user_id, role) VALUES (?, ?, ?)"
        " ON CONFLICT (task_id, user_id) DO UPDATE SET role = excluded.role",
        (task_id, user_id, role),
    )


def remove_person(conn: sqlite3.Connection, task_id: int, user_id: int) -> None:
    conn.execute("DELETE FROM task_person WHERE task_id = ? AND user_id = ?", (task_id, user_id))


_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _clean_date(value: str | None, what: str) -> str | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise Invalid(f"That {what} isn't a date.") from None


def clean(conn: sqlite3.Connection, changes: dict[str, Any]) -> dict[str, Any]:
    """Check and normalise the editable fields; unknown keys are ignored."""
    out: dict[str, Any] = {}
    if "title" in changes:
        out["title"] = clean_title(changes["title"])
    if "notes" in changes:
        out["notes"] = (changes["notes"] or "").replace("\r\n", "\n").strip()
    if "assignee_id" in changes:
        value = str(changes["assignee_id"] or "").strip()
        if not value:
            out["assignee_id"] = None
        else:
            row = conn.execute(
                "SELECT id FROM user WHERE id = ? AND disabled = 0",
                (int(value) if value.isdigit() else -1,),
            ).fetchone()
            if row is None:
                raise Invalid("That person isn't here.")
            out["assignee_id"] = row["id"]
    if "team_id" in changes:
        value = str(changes["team_id"] or "").strip()
        if not value:
            out["team_id"] = None
        else:
            row = conn.execute(
                "SELECT id FROM team WHERE id = ?", (int(value) if value.isdigit() else -1,)
            ).fetchone()
            if row is None:
                raise Invalid("That team isn't here.")
            out["team_id"] = row["id"]
    if "start_date" in changes:
        out["start_date"] = _clean_date(changes["start_date"], "start date")
    if "due_date" in changes:
        out["due_date"] = _clean_date(changes["due_date"], "due date")
    if "due_time" in changes:
        value = (changes["due_time"] or "").strip()[:5]
        if value and not _TIME.match(value):
            raise Invalid("That time isn't HH:MM.")
        out["due_time"] = value or None
    return out


def update(conn: sqlite3.Connection, task_id: int, changes: dict[str, Any]) -> dict[str, Any]:
    """Apply checked changes; returns what was stored. A time without a date is dropped."""
    fields = clean(conn, changes)
    # The schema allows a due time only with a due date: clearing the date clears the time,
    # and a time set on a task with no date is dropped rather than refused.
    if "due_date" in fields and fields["due_date"] is None:
        fields["due_time"] = None
    elif fields.get("due_time") and "due_date" not in fields:
        dated = conn.execute("SELECT due_date FROM task WHERE id = ?", (task_id,)).fetchone()
        if not (dated and dated[0]):
            fields["due_time"] = None
    if not fields:
        return fields
    sets = ", ".join(f"{name} = :{name}" for name in fields)
    conn.execute(
        f"UPDATE task SET {sets}, updated_at = :now WHERE id = :id",
        {**fields, "now": now(), "id": task_id},
    )
    return fields


def set_done(conn: sqlite3.Connection, task_id: int, done: bool) -> None:
    conn.execute(
        "UPDATE task SET completed_at = ?, updated_at = ? WHERE id = ?",
        (now() if done else None, now(), task_id),
    )


def trash(conn: sqlite3.Connection, task_id: int) -> list[int]:
    """Send a task to the trash, and every live subtask under it, at any depth, each marked as
    trashed with it (`trashed_with`). Returns those subtasks' ids."""
    stamp = now()
    conn.execute(
        "UPDATE task SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
        (stamp, stamp, task_id),
    )
    rows = conn.execute(
        "UPDATE task SET deleted_at = ?, updated_at = ?, trashed_with = ?"
        " WHERE id IN (SELECT value FROM json_each(?)) AND deleted_at IS NULL RETURNING id",
        (stamp, stamp, task_id, json.dumps(descendants(conn, task_id))),
    )
    return sorted(r[0] for r in rows)


def restore(conn: sqlite3.Connection, task_id: int) -> list[int]:
    """Bring a task back from the trash, and the subtasks that went with it (not one trashed
    on its own before). Returns those subtasks' ids."""
    stamp = now()
    conn.execute(
        "UPDATE task SET deleted_at = NULL, trashed_with = NULL, updated_at = ? WHERE id = ?",
        (stamp, task_id),
    )
    rows = conn.execute(
        "UPDATE task SET deleted_at = NULL, trashed_with = NULL, updated_at = ?"
        " WHERE trashed_with = ? RETURNING id",
        (stamp, task_id),
    )
    return sorted(r[0] for r in rows)


def move(
    conn: sqlite3.Connection,
    task_id: int,
    *,
    project_id: int,
    section_id: int | None,
    above: int | None = None,
    below: int | None = None,
) -> None:
    """Move a task's home in one project to a section, between two of its tasks.

    `above` and `below` are the tasks that will sit just above and below it, as the person
    dropped it; either may be None. A neighbour that isn't in that section any more (another
    tab moved it) is ignored, so a stale drop still lands somewhere sensible.
    """
    lo = _neighbour(conn, above, project_id, section_id)
    hi = _neighbour(conn, below, project_id, section_id)
    if lo is None and hi is None and (above is not None or below is not None):
        lo = _last(conn, project_id, section_id, excluding=task_id)  # stale: to the end
    elif lo is not None and hi is not None and hi < lo:
        hi = None
    if positions.crowded(lo, hi):
        _renumber(conn, project_id, section_id)
        lo = _neighbour(conn, above, project_id, section_id)
        hi = _neighbour(conn, below, project_id, section_id)
    conn.execute(
        "UPDATE task_home SET section_id = ?, position = ? WHERE task_id = ? AND project_id = ?",
        (section_id, positions.between(lo, hi), task_id, project_id),
    )


def move_to_end(
    conn: sqlite3.Connection, task_id: int, *, project_id: int, section_id: int | None
) -> None:
    """Move a task's home in one project to the end of a section (or of "no section")."""
    conn.execute(
        "UPDATE task_home SET section_id = ?, position = ? WHERE task_id = ? AND project_id = ?",
        (section_id, _end_of(conn, project_id, section_id), task_id, project_id),
    )


def _neighbour(
    conn: sqlite3.Connection, task_id: int | None, project_id: int, section_id: int | None
) -> float | None:
    if task_id is None:
        return None
    row = conn.execute(
        "SELECT position FROM task_home WHERE task_id = ? AND project_id = ? AND section_id IS ?",
        (task_id, project_id, section_id),
    ).fetchone()
    return row[0] if row else None


def _last(
    conn: sqlite3.Connection,
    project_id: int,
    section_id: int | None,
    *,
    excluding: int | None = None,
) -> float | None:
    """The position of the last task in a section, or None when it is empty."""
    return conn.execute(
        "SELECT max(position) FROM task_home"
        " WHERE project_id = ? AND section_id IS ? AND task_id IS NOT ?",
        (project_id, section_id, excluding),
    ).fetchone()[0]


def _end_of(conn: sqlite3.Connection, project_id: int, section_id: int | None) -> float:
    """The position just past the last task in a section."""
    return positions.between(_last(conn, project_id, section_id), None)


def _renumber(conn: sqlite3.Connection, project_id: int, section_id: int | None) -> None:
    rows = conn.execute(
        "SELECT task_id FROM task_home WHERE project_id = ? AND section_id IS ? ORDER BY position",
        (project_id, section_id),
    ).fetchall()
    for i, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE task_home SET position = ? WHERE task_id = ? AND project_id = ?",
            (float(i), row["task_id"], project_id),
        )
