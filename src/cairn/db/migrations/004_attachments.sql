-- Cairn's schema, version 4: attachments (B22).
--
-- Additive only: two new tables and their indexes; no stored row changes.

-- A file's contents, stored once however many attachments name it: `files/<aa>/<sha256>`
-- under the data directory, written once and never changed. `mime` is what Cairn detected
-- from the bytes, never what a browser said. `unreferenced_since` is set by the scheduler's
-- upkeep when no attachment names the blob any more (cleared if one does again); the file and
-- its row go only after 30 days of that, so a restore of a recent backup still finds them.
CREATE TABLE blob (
    id                 INTEGER PRIMARY KEY,
    sha256             TEXT    NOT NULL UNIQUE CHECK (length(sha256) = 64),
    bytes              INTEGER NOT NULL CHECK (bytes >= 0),
    mime               TEXT    NOT NULL,
    created_at         TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    unreferenced_since TEXT
) STRICT;

-- One attachment on a task or on a project (exactly one of the two): a file Cairn stores
-- (`blob_id`) or a link to something kept elsewhere (`url`, never fetched). `name` is display
-- text only; nothing on disk is named from it. Trash is soft: `trashed_at` hides it, and it
-- can be brought back, so a trashed attachment still names its blob.
CREATE TABLE attachment (
    id         INTEGER PRIMARY KEY,
    task_id    INTEGER REFERENCES task (id),
    project_id INTEGER REFERENCES project (id),
    kind       TEXT    NOT NULL CHECK (kind IN ('file', 'link')),
    blob_id    INTEGER REFERENCES blob (id),
    url        TEXT,
    name       TEXT    NOT NULL CHECK (length(name) BETWEEN 1 AND 255),
    added_by   INTEGER NOT NULL REFERENCES user (id),
    added_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    trashed_at TEXT,
    trashed_by INTEGER REFERENCES user (id),
    CHECK ((task_id IS NULL) <> (project_id IS NULL)),
    CHECK ((kind = 'file') = (blob_id IS NOT NULL)),
    CHECK ((kind = 'link') = (url IS NOT NULL))
) STRICT;
-- A task's or a project's attachments, oldest first; a row's paperclip count.
CREATE INDEX attachment_task ON attachment (task_id, id);
CREATE INDEX attachment_project ON attachment (project_id, id);
CREATE INDEX attachment_blob ON attachment (blob_id);
CREATE INDEX attachment_added_by ON attachment (added_by);
CREATE INDEX attachment_trashed_by ON attachment (trashed_by);
