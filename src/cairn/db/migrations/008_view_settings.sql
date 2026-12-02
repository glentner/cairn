-- Cairn's schema, version 8: how each person sees a project's list, kept on the server.
--
-- Additive only: two new tables and an index; no stored row changes. A project with no rows
-- here shows the manual order, as every project did before.

-- A project's default view, set by its editors: one row per setting, `value` JSON. No row
-- means the setting's own default (for `sort`, the manual order).
CREATE TABLE view_default (
    project_id INTEGER NOT NULL REFERENCES project (id),
    key        TEXT    NOT NULL CHECK (key GLOB '[a-z]*' AND key NOT GLOB '*[^a-z_]*'),
    value      TEXT    NOT NULL CHECK (json_valid(value)),
    updated_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (project_id, key)
) STRICT, WITHOUT ROWID;

-- One person's own settings for one project, each overriding the default on its own (a
-- setting with no row here follows view_default), and their own list state.
CREATE TABLE view_personal (
    project_id INTEGER NOT NULL REFERENCES project (id),
    user_id    INTEGER NOT NULL REFERENCES user (id),
    key        TEXT    NOT NULL CHECK (key GLOB '[a-z]*' AND key NOT GLOB '*[^a-z_]*'),
    value      TEXT    NOT NULL CHECK (json_valid(value)),
    updated_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (project_id, user_id, key)
) STRICT, WITHOUT ROWID;
CREATE INDEX view_personal_user ON view_personal (user_id);
