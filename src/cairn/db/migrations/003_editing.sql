-- Cairn's schema, version 3: scoped editing (B19) and the activity log.
--
-- Additive only: two new tables and their indexes; no stored row changes.

-- The people and teams, besides its owner, who may change a project and its structure.
-- Each row names exactly one of a user or a team.
CREATE TABLE project_editor (
    id         INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project (id),
    user_id    INTEGER REFERENCES user (id),
    team_id    INTEGER REFERENCES team (id),
    added_by   INTEGER NOT NULL REFERENCES user (id),
    added_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK ((user_id IS NULL) <> (team_id IS NULL))
) STRICT;
CREATE INDEX project_editor_project ON project_editor (project_id);
CREATE UNIQUE INDEX project_editor_one_user ON project_editor (project_id, user_id)
    WHERE user_id IS NOT NULL;
CREATE UNIQUE INDEX project_editor_one_team ON project_editor (project_id, team_id)
    WHERE team_id IS NOT NULL;
CREATE INDEX project_editor_user ON project_editor (user_id);
CREATE INDEX project_editor_team ON project_editor (team_id);
CREATE INDEX project_editor_added_by ON project_editor (added_by);

-- Every change to a project or a task, one row per field changed, written in the same
-- transaction as the change. `before` and `after` are JSON (null when there was nothing).
-- `project_id` is the project the change is about: the project itself, or the one a task
-- moved in or was added to; NULL for a task's own fields. A task's history hides rows about
-- a project its viewer can't see. `restores` names the row a restore took its value from.
CREATE TABLE activity (
    id          INTEGER PRIMARY KEY,
    actor_id    INTEGER NOT NULL REFERENCES user (id),
    at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    target_kind TEXT    NOT NULL CHECK (target_kind IN ('project', 'task')),
    target_id   INTEGER NOT NULL,
    project_id  INTEGER REFERENCES project (id),
    field       TEXT    NOT NULL,
    before      TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(before)),
    after       TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(after)),
    via_api     INTEGER NOT NULL DEFAULT 0 CHECK (via_api IN (0, 1)),
    restores    INTEGER REFERENCES activity (id)
) STRICT;
-- A task's (or a project's own) history, newest first: target, then id descending.
CREATE INDEX activity_target ON activity (target_kind, target_id, id DESC);
-- A project's history, its tasks' moves and homes included, newest first.
CREATE INDEX activity_project ON activity (project_id, id DESC);
CREATE INDEX activity_actor ON activity (actor_id);
CREATE INDEX activity_restores ON activity (restores);
