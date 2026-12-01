-- Cairn's schema, version 7: a custom field can hold a team.
--
-- Additive only: one more name in field.type's CHECK, one new column and its index; no stored
-- row changes.

-- SQLite can't alter a CHECK in place, and rebuilding `field` means dropping a table five
-- others reference, with foreign keys on (a migration's transaction can't turn them off). A
-- CHECK that only widens may instead be edited in the stored schema, the procedure SQLite
-- documents for loosening a constraint (lang_altertable.html, "Making Other Kinds Of Table
-- Schema Changes"): every stored row already satisfies the new one. The ALTER TABLE below
-- must follow the edit in this same transaction: it re-parses the whole schema (a malformed
-- edit fails and rolls back) and bumps the schema cookie, which the edit alone doesn't, so
-- every open connection reloads the new definition.
PRAGMA writable_schema = ON;
UPDATE sqlite_schema
   SET sql = replace(sql, '''multi_select'', ''person''))',
                          '''multi_select'', ''person'',' || char(10) ||
                          '                                                 ''team''))')
 WHERE type = 'table' AND name = 'field';
PRAGMA writable_schema = OFF;

-- The migration fails, and rolls back whole, unless the edit landed.
CREATE TEMP TABLE migration_guard (matched INTEGER NOT NULL CHECK (matched = 1));
INSERT INTO migration_guard
SELECT count(*) FROM sqlite_schema
 WHERE type = 'table' AND name = 'field'
   AND instr(sql, '''team''))') > 0
   AND instr(sql, '''person''))') = 0;
DROP TABLE migration_guard;

-- A team field's value names its team, as a person field's names its person (user_id).
-- Teams are never deleted, so the reference always holds.
ALTER TABLE task_value ADD COLUMN team_id INTEGER REFERENCES team (id);
CREATE INDEX task_value_team ON task_value (team_id);
