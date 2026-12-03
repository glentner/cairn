-- Cairn's schema, version 10: each backup run's copy to the bucket, when one is set.
--
-- Additive only: three columns on `backup_run`, shaped like its own `finished_at`, `ok` and
-- `error`. `copy_ok` is NULL for a run that copied nothing (no bucket, or not a good backup).

ALTER TABLE backup_run ADD COLUMN copy_finished_at TEXT;
ALTER TABLE backup_run ADD COLUMN copy_ok INTEGER CHECK (copy_ok IN (0, 1));
ALTER TABLE backup_run ADD COLUMN copy_error TEXT NOT NULL DEFAULT '';
