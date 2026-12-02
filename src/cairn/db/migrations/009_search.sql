-- Cairn's schema, version 9: a full-text index over the words people search for.
--
-- Additive only: five FTS5 virtual tables (with the shadow tables FTS5 keeps for each), fifteen
-- triggers, and each index filled from the rows already stored; no stored row changes.
--
-- One index per kind, each over the text search matches on: a task's title and notes, a
-- project's name, a person's names and email, a team's name and description, a comment's body.
-- Each is an external-content table: it keeps only the index, reads the text from its own
-- table, and its rowid is that row's id. Whether a row may be shown (visibility, the trash,
-- deleted comments, disabled people) is decided when searching, from the base tables, so
-- nothing here changes when a project goes private or a task moves.
--
-- `unicode61 remove_diacritics 2` folds case and Latin accents, and splits words on anything
-- that isn't a letter or digit, so `pembry` starts a word of `ada.pembry`. The prefix
-- indexes ('1 2') make the first one or two letters of a search as quick as a whole word.
--
-- These tables are the schema's exception to 001's conventions: SQLite can't make a virtual
-- table STRICT, and FTS5 keys each row by its rowid.
--
-- The triggers keep each index in step inside the writer's own transaction, whatever door the
-- write came through. An update re-indexes a row only when its id or a searched column
-- changed; the triggers name no columns after UPDATE, since an UPDATE that spells the id
-- `rowid` fires no `UPDATE OF id` trigger. The index stays right only while every write fires
-- them: AGENTS.md § Invariants 3 says what would bypass them.

CREATE VIRTUAL TABLE task_fts USING fts5(
    title, notes,
    content = 'task', content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2', prefix = '1 2'
);

CREATE VIRTUAL TABLE project_fts USING fts5(
    name,
    content = 'project', content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2', prefix = '1 2'
);

CREATE VIRTUAL TABLE user_fts USING fts5(
    display_name, username, email,
    content = 'user', content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2', prefix = '1 2'
);

CREATE VIRTUAL TABLE team_fts USING fts5(
    name, description,
    content = 'team', content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2', prefix = '1 2'
);

CREATE VIRTUAL TABLE comment_fts USING fts5(
    body,
    content = 'comment', content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2', prefix = '1 2'
);

-- Tasks ------------------------------------------------------------------------------------

CREATE TRIGGER task_fts_ai AFTER INSERT ON task BEGIN
    INSERT INTO task_fts (rowid, title, notes) VALUES (new.id, new.title, new.notes);
END;

CREATE TRIGGER task_fts_au AFTER UPDATE ON task
    WHEN old.id IS NOT new.id OR old.title IS NOT new.title
        OR old.notes IS NOT new.notes BEGIN
    INSERT INTO task_fts (task_fts, rowid, title, notes)
        VALUES ('delete', old.id, old.title, old.notes);
    INSERT INTO task_fts (rowid, title, notes) VALUES (new.id, new.title, new.notes);
END;

CREATE TRIGGER task_fts_ad AFTER DELETE ON task BEGIN
    INSERT INTO task_fts (task_fts, rowid, title, notes)
        VALUES ('delete', old.id, old.title, old.notes);
END;

-- Projects ---------------------------------------------------------------------------------

CREATE TRIGGER project_fts_ai AFTER INSERT ON project BEGIN
    INSERT INTO project_fts (rowid, name) VALUES (new.id, new.name);
END;

CREATE TRIGGER project_fts_au AFTER UPDATE ON project
    WHEN old.id IS NOT new.id OR old.name IS NOT new.name BEGIN
    INSERT INTO project_fts (project_fts, rowid, name) VALUES ('delete', old.id, old.name);
    INSERT INTO project_fts (rowid, name) VALUES (new.id, new.name);
END;

CREATE TRIGGER project_fts_ad AFTER DELETE ON project BEGIN
    INSERT INTO project_fts (project_fts, rowid, name) VALUES ('delete', old.id, old.name);
END;

-- People -----------------------------------------------------------------------------------

CREATE TRIGGER user_fts_ai AFTER INSERT ON user BEGIN
    INSERT INTO user_fts (rowid, display_name, username, email)
        VALUES (new.id, new.display_name, new.username, new.email);
END;

CREATE TRIGGER user_fts_au AFTER UPDATE ON user
    WHEN old.id IS NOT new.id OR old.display_name IS NOT new.display_name
        OR old.username IS NOT new.username OR old.email IS NOT new.email BEGIN
    INSERT INTO user_fts (user_fts, rowid, display_name, username, email)
        VALUES ('delete', old.id, old.display_name, old.username, old.email);
    INSERT INTO user_fts (rowid, display_name, username, email)
        VALUES (new.id, new.display_name, new.username, new.email);
END;

CREATE TRIGGER user_fts_ad AFTER DELETE ON user BEGIN
    INSERT INTO user_fts (user_fts, rowid, display_name, username, email)
        VALUES ('delete', old.id, old.display_name, old.username, old.email);
END;

-- Teams ------------------------------------------------------------------------------------

CREATE TRIGGER team_fts_ai AFTER INSERT ON team BEGIN
    INSERT INTO team_fts (rowid, name, description) VALUES (new.id, new.name, new.description);
END;

CREATE TRIGGER team_fts_au AFTER UPDATE ON team
    WHEN old.id IS NOT new.id OR old.name IS NOT new.name
        OR old.description IS NOT new.description BEGIN
    INSERT INTO team_fts (team_fts, rowid, name, description)
        VALUES ('delete', old.id, old.name, old.description);
    INSERT INTO team_fts (rowid, name, description) VALUES (new.id, new.name, new.description);
END;

CREATE TRIGGER team_fts_ad AFTER DELETE ON team BEGIN
    INSERT INTO team_fts (team_fts, rowid, name, description)
        VALUES ('delete', old.id, old.name, old.description);
END;

-- Comments ---------------------------------------------------------------------------------

CREATE TRIGGER comment_fts_ai AFTER INSERT ON comment BEGIN
    INSERT INTO comment_fts (rowid, body) VALUES (new.id, new.body);
END;

CREATE TRIGGER comment_fts_au AFTER UPDATE ON comment
    WHEN old.id IS NOT new.id OR old.body IS NOT new.body BEGIN
    INSERT INTO comment_fts (comment_fts, rowid, body) VALUES ('delete', old.id, old.body);
    INSERT INTO comment_fts (rowid, body) VALUES (new.id, new.body);
END;

CREATE TRIGGER comment_fts_ad AFTER DELETE ON comment BEGIN
    INSERT INTO comment_fts (comment_fts, rowid, body) VALUES ('delete', old.id, old.body);
END;

-- What is already stored -------------------------------------------------------------------

INSERT INTO task_fts (task_fts) VALUES ('rebuild');
INSERT INTO project_fts (project_fts) VALUES ('rebuild');
INSERT INTO user_fts (user_fts) VALUES ('rebuild');
INSERT INTO team_fts (team_fts) VALUES ('rebuild');
INSERT INTO comment_fts (comment_fts) VALUES ('rebuild');
