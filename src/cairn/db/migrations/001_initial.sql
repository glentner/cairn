-- Cairn's schema, version 1.
--
-- Conventions, once for every table:
--   * Every table is STRICT and keyed by INTEGER PRIMARY KEY (the rowid). Ids appear in URLs.
--   * Instants are UTC ISO-8601 text, 'YYYY-MM-DDTHH:MM:SSZ', so they sort and read as text.
--   * Dates are 'YYYY-MM-DD' text; a time of day is 'HH:MM' text.
--   * Booleans are INTEGER 0 or 1.
--   * A NULL instant means "hasn't happened": completed_at, archived_at, revoked_at, used_at.
--   * Every foreign-key column has an index.

-- People and the ways in -------------------------------------------------------------------

CREATE TABLE user (
    id            INTEGER PRIMARY KEY,
    username      TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    display_name  TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash TEXT    NOT NULL,
    is_admin      INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1)),
    disabled      INTEGER NOT NULL DEFAULT 0 CHECK (disabled IN (0, 1)),
    session_epoch INTEGER NOT NULL DEFAULT 0,  -- bumping it signs the user out everywhere
    colour        TEXT    NOT NULL DEFAULT 'sky',
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
) STRICT;

-- A door is a single-use way in, bound to one email: 'join' for a new person,
-- 'reset' for an existing one. The token and the code are stored only as hashes.
CREATE TABLE door (
    id          INTEGER PRIMARY KEY,
    purpose     TEXT    NOT NULL CHECK (purpose IN ('join', 'reset')),
    email       TEXT    NOT NULL CHECK (email = lower(email)),
    user_id     INTEGER REFERENCES user (id),
    token_hash  TEXT    NOT NULL UNIQUE,
    code_hash   TEXT    NOT NULL,
    tries_left  INTEGER NOT NULL,
    is_admin    INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1)),
    note        TEXT    NOT NULL DEFAULT '',
    created_by  INTEGER REFERENCES user (id),  -- NULL when made from the command line
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expires_at  TEXT    NOT NULL,
    used_at     TEXT,
    revoked_at  TEXT,
    CHECK ((purpose = 'reset') = (user_id IS NOT NULL))
) STRICT;
CREATE INDEX door_email_open ON door (email) WHERE used_at IS NULL AND revoked_at IS NULL;
CREATE INDEX door_user ON door (user_id);
CREATE INDEX door_created_by ON door (created_by);

CREATE TABLE api_key (
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES user (id),
    key_id       TEXT    NOT NULL UNIQUE,  -- public, 'ck_…'
    secret_hash  TEXT    NOT NULL,
    label        TEXT    NOT NULL DEFAULT '',
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    last_used_at TEXT,
    revoked_at   TEXT
) STRICT;
CREATE INDEX api_key_user ON api_key (user_id);

CREATE TABLE backup_run (
    id          INTEGER PRIMARY KEY,
    file        TEXT    NOT NULL,
    started_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    finished_at TEXT,
    bytes       INTEGER,
    ok          INTEGER CHECK (ok IN (0, 1)),
    error       TEXT    NOT NULL DEFAULT ''
) STRICT;

-- Teams ------------------------------------------------------------------------------------

CREATE TABLE team (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    slug        TEXT    NOT NULL UNIQUE,
    colour      TEXT    NOT NULL DEFAULT 'lilac',
    description TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
) STRICT;

CREATE TABLE team_member (
    team_id INTEGER NOT NULL REFERENCES team (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES user (id),
    PRIMARY KEY (team_id, user_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX team_member_user ON team_member (user_id, team_id);

-- Projects and sections --------------------------------------------------------------------

CREATE TABLE project (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    icon        TEXT    NOT NULL DEFAULT '',  -- an emoji, or empty for a colour dot
    colour      TEXT    NOT NULL DEFAULT 'sky',
    visibility  TEXT    NOT NULL CHECK (visibility IN ('public', 'private')),
    owner_id    INTEGER NOT NULL REFERENCES user (id),
    is_inbox    INTEGER NOT NULL DEFAULT 0 CHECK (is_inbox IN (0, 1)),
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    archived_at TEXT
) STRICT;
CREATE INDEX project_owner ON project (owner_id);
CREATE INDEX project_public ON project (name) WHERE visibility = 'public' AND archived_at IS NULL;
CREATE UNIQUE INDEX project_one_inbox ON project (owner_id) WHERE is_inbox = 1;

CREATE TABLE section (
    id         INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project (id),
    name       TEXT    NOT NULL,
    position   REAL    NOT NULL
) STRICT;
CREATE INDEX section_project ON section (project_id, position);

-- Tasks ------------------------------------------------------------------------------------

CREATE TABLE task (
    id           INTEGER PRIMARY KEY,
    title        TEXT    NOT NULL,
    notes        TEXT    NOT NULL DEFAULT '',  -- Markdown
    created_by   INTEGER NOT NULL REFERENCES user (id),
    assignee_id  INTEGER REFERENCES user (id),
    team_id      INTEGER REFERENCES team (id),
    start_date   TEXT,
    due_date     TEXT,
    due_time     TEXT,
    completed_at TEXT,
    parent_id    INTEGER REFERENCES task (id),
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    deleted_at   TEXT,
    CHECK (due_time IS NULL OR due_date IS NOT NULL)
) STRICT;
CREATE INDEX task_created_by ON task (created_by);
CREATE INDEX task_assignee_open ON task (assignee_id, due_date)
    WHERE completed_at IS NULL AND deleted_at IS NULL;
CREATE INDEX task_assignee ON task (assignee_id);
CREATE INDEX task_team_open ON task (team_id, due_date)
    WHERE completed_at IS NULL AND deleted_at IS NULL;
CREATE INDEX task_team ON task (team_id);
CREATE INDEX task_parent ON task (parent_id);

-- A task lives in one or more projects, each with its own section and position.
CREATE TABLE task_home (
    task_id    INTEGER NOT NULL REFERENCES task (id),
    project_id INTEGER NOT NULL REFERENCES project (id),
    section_id INTEGER REFERENCES section (id),  -- NULL: above the first section
    position   REAL    NOT NULL,
    PRIMARY KEY (task_id, project_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX task_home_project ON task_home (project_id, section_id, position);
CREATE INDEX task_home_section ON task_home (section_id);

CREATE TABLE task_person (
    task_id INTEGER NOT NULL REFERENCES task (id),
    user_id INTEGER NOT NULL REFERENCES user (id),
    role    TEXT    NOT NULL CHECK (role IN ('involved', 'interested')),
    PRIMARY KEY (task_id, user_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX task_person_user ON task_person (user_id);

-- Custom fields ----------------------------------------------------------------------------

-- Fields live in one shared library; a project shows some of them as columns.
CREATE TABLE field (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    type        TEXT    NOT NULL CHECK (type IN ('text', 'number', 'date', 'datetime',
                                                 'single_select', 'multi_select', 'person')),
    settings    TEXT    NOT NULL DEFAULT '{}' CHECK (json_valid(settings)),
    created_by  INTEGER NOT NULL REFERENCES user (id),
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    archived_at TEXT
) STRICT;
CREATE INDEX field_created_by ON field (created_by);

CREATE TABLE field_option (
    id       INTEGER PRIMARY KEY,
    field_id INTEGER NOT NULL REFERENCES field (id),
    label    TEXT    NOT NULL,
    colour   TEXT    NOT NULL DEFAULT 'sky',
    position REAL    NOT NULL
) STRICT;
CREATE INDEX field_option_field ON field_option (field_id, position);

CREATE TABLE project_field (
    project_id INTEGER NOT NULL REFERENCES project (id),
    field_id   INTEGER NOT NULL REFERENCES field (id),
    position   REAL    NOT NULL,
    PRIMARY KEY (project_id, field_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX project_field_field ON project_field (field_id);

-- One value per task and field, whichever project shows it. Exactly one column is used,
-- by the field's type: text, date and datetime in value_text; number in value_number;
-- single select in option_id; person in user_id. Multi select uses task_value_option.
CREATE TABLE task_value (
    task_id      INTEGER NOT NULL REFERENCES task (id),
    field_id     INTEGER NOT NULL REFERENCES field (id),
    value_text   TEXT,
    value_number REAL,
    option_id    INTEGER REFERENCES field_option (id),
    user_id      INTEGER REFERENCES user (id),
    PRIMARY KEY (task_id, field_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX task_value_field ON task_value (field_id);
CREATE INDEX task_value_option_ref ON task_value (option_id);
CREATE INDEX task_value_user ON task_value (user_id);

CREATE TABLE task_value_option (
    task_id   INTEGER NOT NULL REFERENCES task (id),
    field_id  INTEGER NOT NULL REFERENCES field (id),
    option_id INTEGER NOT NULL REFERENCES field_option (id),
    PRIMARY KEY (task_id, field_id, option_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX task_value_option_field ON task_value_option (field_id);
CREATE INDEX task_value_option_option ON task_value_option (option_id);

-- Conversation -----------------------------------------------------------------------------

CREATE TABLE comment (
    id         INTEGER PRIMARY KEY,
    task_id    INTEGER NOT NULL REFERENCES task (id),
    author_id  INTEGER NOT NULL REFERENCES user (id),
    body       TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    edited_at  TEXT,
    deleted_at TEXT
) STRICT;
CREATE INDEX comment_task ON comment (task_id, created_at);
CREATE INDEX comment_author ON comment (author_id);
