"""What a task waits on: one directed relation between two tasks, "A is blocked by B".

It is stored once, as a `dependency` row, and read from both ends: the waiting task's
"Blocked by" and the blocker's "Blocking" are the same row. It is a dependency, never a
"link", which on a task means a URL.

The rule, once: **a dependency exists for a viewer exactly when they can see both tasks and
neither is in the trash** (B8). The task a request names is checked at the door (its route's
404); every read here keeps the other end only while it is live and visible, by naming it `t`
so `visibility.TASK_VISIBLE` splices in unchanged. Rows outlive the trash, so a restored task
has its dependencies back.

The stored graph never holds a loop. Adding "A waits on B" walks everything B already waits
on, over every stored row, trashed and hidden ones included, so a later restore can't close
one; the walk runs on the writer, inside the add's own transaction, so two crossing adds
can't both pass. A refusal names only the two tasks the person chose, never the path between
them, which can run through tasks they can't see.

One read, `blockers`, answers what each drawn task waits on: its blocked mark and a
milestone's count are counted from it, and the graph draws its arrows from the same ids, so
the arrows cost no statement of their own.

Each change writes one activity row, on the waiting task (`blocked_by`, `{"task": id}`
before or after), in the same transaction, and only when a row changed: adding one that is
there, or removing one that isn't, changes nothing.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from cairn.db import activity
from cairn.db.activity import Actor
from cairn.db.tasks import Invalid
from cairn.db.visibility import TASK_VISIBLE

# The other end, `t`, is there for the viewer: live and visible.
_SHOWN = f"t.deleted_at IS NULL AND {TASK_VISIBLE}"

# Both directions of one task in one statement, each in the order its other end was made.
_OF_TASK = f"""
SELECT 'blocked_by' AS side, t.id, t.title, t.completed_at
  FROM dependency d JOIN task t ON t.id = d.blocker_id
 WHERE d.task_id = :task AND {_SHOWN}
UNION ALL
SELECT 'blocking' AS side, t.id, t.title, t.completed_at
  FROM dependency d JOIN task t ON t.id = d.task_id
 WHERE d.blocker_id = :task AND {_SHOWN}
 ORDER BY side, id
"""

# For each live task asked, every blocker the viewer sees, and whether it is done: one read
# that answers both a task's counts and, for the graph, which tasks its arrows come from.
_BLOCKERS = f"""
SELECT d.task_id, d.blocker_id, t.completed_at IS NOT NULL AS done
  FROM dependency d
  JOIN task s ON s.id = d.task_id
  JOIN task t ON t.id = d.blocker_id
 WHERE d.task_id IN (SELECT value FROM json_each(:ids)) AND s.deleted_at IS NULL AND {_SHOWN}
"""

# Whether `:task` is among what `:blocker` already waits on, at any distance. `UNION`, never
# `UNION ALL`: it visits each task once, so it ends on any graph and stays quick on one where
# many paths meet.
_WALK = """
WITH RECURSIVE up(id) AS (
    SELECT :blocker
    UNION
    SELECT d.blocker_id FROM dependency d JOIN up ON d.task_id = up.id
)
SELECT 1 FROM up WHERE id = :task LIMIT 1
"""

# A refusal names two titles; cut, they stay inside what the page's toast shows.
_TITLE_SHOWN = 60


@dataclass(frozen=True)
class Blockers:
    """A task's blockers as its viewer sees them: how many, how many are done, and which."""

    done: int
    total: int
    ids: frozenset[int] = frozenset()

    @property
    def open(self) -> int:
        return self.total - self.done


def of_task(
    conn: sqlite3.Connection, user_id: int, task_id: int
) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
    """What the task waits on, and what waits on it: each `(id, title, completed_at)`."""
    rows = conn.execute(_OF_TASK, {"task": task_id, "me": user_id}).fetchall()
    return (
        [r for r in rows if r["side"] == "blocked_by"],
        [r for r in rows if r["side"] == "blocking"],
    )


def blockers(conn: sqlite3.Connection, user_id: int, task_ids: list[int]) -> dict[int, Blockers]:
    """Each task's blockers, in one statement however many tasks; every id asked is answered
    (a task in the trash has none). The read is one row per blocker, counted here."""
    seen: dict[int, list[tuple[int, bool]]] = {task_id: [] for task_id in task_ids}
    if task_ids:
        for row in conn.execute(_BLOCKERS, {"ids": json.dumps(task_ids), "me": user_id}):
            seen[row["task_id"]].append((row["blocker_id"], bool(row["done"])))
    return {
        task_id: Blockers(
            done=sum(done for _, done in ends),
            total=len(ends),
            ids=frozenset(blocker for blocker, _ in ends),
        )
        for task_id, ends in seen.items()
    }


def _cut(title: str) -> str:
    return title if len(title) <= _TITLE_SHOWN else title[: _TITLE_SHOWN - 1] + "…"


def add(conn: sqlite3.Connection, who: Actor, task_id: int, blocker_id: int) -> bool:
    """Say `task_id` waits on `blocker_id`, inside the caller's write; True when a row went in.

    Refuses (`Invalid`) a task waiting on itself, and one that would close a loop."""
    if task_id == blocker_id:
        raise Invalid("A task can't wait on itself.")
    if conn.execute(_WALK, {"task": task_id, "blocker": blocker_id}).fetchone():
        titles = dict(
            conn.execute("SELECT id, title FROM task WHERE id IN (?, ?)", (task_id, blocker_id))
        )
        chosen, this = _cut(titles[blocker_id]), _cut(titles[task_id])
        raise Invalid(f"“{chosen}” already waits on “{this}”.")
    added = conn.execute(
        "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
        (task_id, blocker_id),
    ).rowcount
    if added:
        activity.task(conn, who, task_id, "blocked_by", None, {"task": blocker_id})
    return bool(added)


def remove(conn: sqlite3.Connection, who: Actor, task_id: int, blocker_id: int) -> bool:
    """`task_id` no longer waits on `blocker_id`, inside the caller's write; True when a row
    went."""
    gone = conn.execute(
        "DELETE FROM dependency WHERE task_id = ? AND blocker_id = ? RETURNING 1",
        (task_id, blocker_id),
    ).fetchone()
    if gone:
        activity.task(conn, who, task_id, "blocked_by", {"task": blocker_id}, None)
    return gone is not None
