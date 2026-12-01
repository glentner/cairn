-- Cairn's schema, version 6: changes to the shared field library are logged.
--
-- Additive only: one new table and its indexes; no stored row changes.

-- Every change to the shared field library, one row per value changed, written in the same
-- transaction as the change. A row belongs to its field, not to any project; `option_id` names
-- the option for an option's change (NULL for the field's own). `before` and `after` are JSON.
CREATE TABLE field_activity (
    id        INTEGER PRIMARY KEY,
    actor_id  INTEGER NOT NULL REFERENCES user (id),
    at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    field_id  INTEGER NOT NULL REFERENCES field (id),
    option_id INTEGER REFERENCES field_option (id),
    what      TEXT    NOT NULL,
    before    TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(before)),
    after     TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(after)),
    via_api   INTEGER NOT NULL DEFAULT 0 CHECK (via_api IN (0, 1))
) STRICT;
-- A field's history, its options' included, newest first.
CREATE INDEX field_activity_field ON field_activity (field_id, id DESC);
CREATE INDEX field_activity_option ON field_activity (option_id) WHERE option_id IS NOT NULL;
CREATE INDEX field_activity_actor ON field_activity (actor_id);
