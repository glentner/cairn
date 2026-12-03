-- Cairn's schema, version 12: a task can be a milestone.
--
-- Additive only: one new column; every stored task reads 0, an ordinary task.

-- A milestone is a task that marks the end of a stretch of work. Its work is what it is
-- blocked by (`dependency`), and its progress is how much of that is done; nothing else about
-- it differs from a task. Nothing filters or sorts by it, so it has no index, and it is not
-- searched, so the index triggers never fire on it.
ALTER TABLE task ADD COLUMN milestone INTEGER NOT NULL DEFAULT 0 CHECK (milestone IN (0, 1));
