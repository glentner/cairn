-- Cairn's schema, version 11: a task can wait on other tasks (task dependencies).
--
-- Additive only: one new table and its index; no stored row changes.

-- "task_id is blocked by blocker_id", stored once: the waiting task's "Blocked by" reads it
-- one way, the blocker's "Blocking" the other, through the index. Who added it and when are
-- in the waiting task's activity row. Tasks are only ever sent to the trash, never deleted,
-- so a row outlives the trash: reads leave it out while either end is trashed, and a restore
-- brings it back with no code. Nothing here is searched, so it has no index triggers.
CREATE TABLE dependency (
    task_id    INTEGER NOT NULL REFERENCES task (id),
    blocker_id INTEGER NOT NULL REFERENCES task (id),
    PRIMARY KEY (task_id, blocker_id),
    CHECK (task_id <> blocker_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX dependency_blocker ON dependency (blocker_id);
