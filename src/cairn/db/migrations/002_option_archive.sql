-- Cairn's schema, version 2: a select field's option can be archived.
--
-- An archived option leaves the pickers, but the tasks that hold it keep it and still show
-- it, so archiving never rewrites a value. NULL means "not archived", as everywhere else.

ALTER TABLE field_option ADD COLUMN archived_at TEXT;
