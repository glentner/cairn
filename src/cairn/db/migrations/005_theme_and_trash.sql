-- Cairn's schema, version 5: a person's theme, and which subtasks went to the trash with a task.
--
-- Additive only: two new columns; no stored row changes.

-- Light, dark, or the device's own choice ('system', the default): each person's, kept here so
-- the server can write it on the page before anything paints.
ALTER TABLE user ADD COLUMN theme TEXT NOT NULL DEFAULT 'system'
    CHECK (theme IN ('system', 'light', 'dark'));

-- Trashing a task trashes its live subtasks too; each of those names the task whose trashing
-- took it, so restoring that task brings back exactly those, and not a subtask trashed on its
-- own before. NULL for a live task and for one trashed by itself.
ALTER TABLE task ADD COLUMN trashed_with INTEGER REFERENCES task (id);
CREATE INDEX task_trashed_with ON task (trashed_with) WHERE trashed_with IS NOT NULL;
