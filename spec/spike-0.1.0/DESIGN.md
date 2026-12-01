# Cairn — design for the spike

> **Frozen record of the 0.1.0 spike (2026-11-30), kept as written when the repo joined the
> factory.** It is not updated. The rules it set are `AGENTS.md` § Invariants; the work it left
> open is `ROADMAP.md` and `issues/`; later design lives in each cycle's `spec/{slug}/`. Code,
> docs and tests cite its sections (§5) and binding items (B8, B19, …) by number. This copy leaves
> out names of people other than the maintainer and the paths of the private notes it was
> written in; nothing it decided is changed.
>
> The identity studies it cites are beside it: `cairn-1-directions.pdf` (study 1) and
> `cairn-2-pebble-language.pdf` (study 2).

Written 2026-11-30 from Geoffrey Lentner's spec (chat, 2026-11-30, quoted where it binds) by
Ares, the agent that plans his work; Clio, a coding agent, built Cairn from it in one day.
§2 binds. §3 is Ares's defaults: Clio may change any of them and says so, with the reason, in the
end-of-spike report. Anything neither section settles is Clio's call during the spike, never a
reason to stop.

**Amended 2026-11-30, afternoon,** on Geoffrey's second message: B13–B16 added; §3's SQLite, Auth,
Backups and Deployment rewritten; §4 and §5 updated. Where the morning text and this one differ,
this one wins.

## 1. Why, and the name

PEARC28's general co-chairs needed somewhere to keep the conference's plan, and the free tier of
the hosted tracker they started on stopped fitting it. So: "plan for a code spike, where we hack
... unrestricted to create a new solution that serves at least what we need."

"*I AM NOT* asking you to reverse engineer Asana or even 'clone' it per se." Asana is the reference
for what he liked, nothing more: no Asana names, assets, copy, layouts or API shapes are copied.

**Cairn.** A cairn is a stack of stones that marks the trail for whoever comes next. A conference
committee works that way: each year's chairs leave the plan for the next. The stones are soft and
rounded, the word is short, and `cairn` reads well as a command. PyPI's `cairn` is taken by an
unrelated package, which matters only if this is ever published there.

## 2. Binding — Geoffrey, chat 2026-11-30

- **B1. SQLite,** "using our known best-practices there for high-performance SQLite."
- **B2. Python and Litestar,** "as we have some of our other projects."
- **B3.** "I want it to be clean and beautiful so I can understand the code myself."
- **B4.** "The front-end should use HTMX with components instead of full-page loads."
- **B5. Invites.** "a management and admin dashboard for me to be able to 'invite' folks using a
  special link that gets them in the door where they can set up their own username/email and
  password, where we then use key/secret and JWT based authentication for the backend."
- **B6. Layout.** "The main view will have project selectors on the left." "I want primarily to
  focus on the list view as in Asana."
- **B7. Multi-homing.** "A task can belong to 1 or more projects and be visible from each."
- **B8. Visibility.** "We don't need any fancy permissioning system. Users can have private projects
  and public projects that all users of the server can see and interact with. If it's public it's
  public if it's private it's private. Tasks can belong to both kinds."
- **B9. Teams.** "tasks can have a 'team' owning them as in how GitHub has teams so I can abstract
  that part and change who is a member of a committee without needing to go re-assign all the tasks."
- **B10. People.** "another way to list humans on the task who are interested or involved."
- **B11. Custom fields.** "just like in Asana where I can have it be a single or multiple selector,
  datetime, text field, number, etc."
- **B12. Feel.** "I want the interface to be 'fun' and 'soft' and not to rigid aesthetically. I vibe
  more with Apple than I do with Microsoft."
- **B13. Deployment.** "I'm going to deploy this to my personal Digital Ocean server where lentner.io
  runs. Each Cairn server is an instance of the app with a single SQLite server." "For the time
  being, I'll just borrow cairn.lentner.io."
- **B14. Backups.** "an automated backup solution with scheduled tasks in the backend so we can
  'VACUUM INTO' some named /var/lib/cairn/backups/{timestamp}.db which will let us migrate to a new
  server at a later point."
- **B15. Invites bound to an email, with a code.** "I want to be able to say add [a co-chair] by
  putting in [their] email address and generating the link and sending it to [them], and have that
  link only work with [their] email address and be single-use (requiring another generation if we
  need to)." "we don't need email right now, I'll send email by hand with the invite link and an
  8-digit code they can enter. When [they open] the link, [they]'ll have to put in [their] email and
  that code, which will take [them] to a new screen where [they] can choose a new password. This mechanism is also how password recovery
  can work." And: "This doesn't have to be too too sophisticated because we aren't running an
  enterprise with a million daily-active users, this is just our thing."
- **B16. SQLite practice.** "I don't want you to necessarily have the baggage of HyperShell, this is
  a different application." The reference is Aaron Francis's High Performance SQLite
  (highperformancesqlite.com): "all the best practices for getting the most out of modern SQLite
  (schema, IDs, joins, WAL-mode, caching, etc)." B1's "our known best-practices" means this.
- **B17. Identity** (Geoffrey, chat 2026-11-30, on `cairn-2-pebble-language.pdf`): "Yes on
  Pebbles as the mark. Yes on coral capstone. Yes on Nunito for the wordmark." "I like the idea of
  the capstone taking the projects color." On motion: "the whole stack could 'drop' in succession
  almost like a deck of cards getting shuffled. It's a really nice 'loading' animation too! I'm not
  sure all the places we'll take the animation, but it's nice to have that available to us."
- **B18. Phone and PWA** (Geoffrey, chat 2026-11-30): "design this with a PWA responsive design in
  mind. If I host this on the web, I'd like to be able to sign-in on my phone and add it to my dock on
  the iphone as a PWA, with our new logo, and have the layout of the web interface gracefully adapt
  to the dimensions available on mobile."
- **B19. Scoped editing** (Geoffrey, chat 2026-11-30), which narrows B8: "I'm concerned about
  ignorant users I invite clobbering my projects and them running a muck on my data." "if I create a
  project board and then start adding tasks to it, I want everyone on the server to be able to see
  that board, but I don't want them to be able to change anything about the project, and only be
  able to change the fields or data on a task assigned to them or their team specifically." He
  adopted Ares's model below, defaults included ("Yes, as proposed"). On marking what can't be
  edited: "I'm okay with including some kind of visual indicator of some kind to indicate that some
  data is not editable"; he chose all five marks in Editing → The interface.
- **B20. MCP** (Geoffrey, in Clio's session, 2026-11-30, about 14:10): "Once we have the API in place, a really
  strait forward FastMCP service at `/mcp` would complete the effort. Ares needs to be able to talk to
  server to manage the tasks for me." Slice 10: FastMCP mounted in the same
  process, thin tools over the `/api/v1` functions, each through visibility and `can_edit`, the API
  key per request.
- **B21. A resizable pane** (Geoffrey, chat 2026-11-30, using the deployed server): "the ability to
  drag to resize task detail pane. Right now it's a fixed width, which isn't the end of the world,
  but would be nice to be able to resize it to be wider."
- **B22. Attachments** (Geoffrey, chat 2026-11-30): "the ability to upload an attachment to a task or a
  project itself"; "viewers for certain attachment types (PDF, CSV or similar data, and any plain text
  file with special rich syntax highlighting for markdown). We don't need a file editor in the app of
  course. But I like the idea of having a proper file upload/download capability targeting a task or
  project. But not all of them need to be stored by cairn, for remote artifacts I want to attach
  remote links for which you can have a little icon. So a storage icon for stored artifacts, and a
  link icon for remote artifacts, and a file type icon for what it is (for link if we're not sure it
  can have a provider icon like Google 'G' or something - whatever makes sense)." Context: "All
  PEARC conferences have a dedicated Google Drive, so all our shared artifacts can go there."

## 3. Defaults — Ares's, Clio judges

### Stack
- A uv project, `src/cairn/`, Python 3.12 or later. Litestar at its current release, pinned; check
  JWT cookie auth, the HTMX plugin, CSRF and the Jinja engine against that release's docs.
- Jinja templates, one partial per component (`components/task_row.html`, `task_detail.html`,
  `field_cell.html`, `sidebar.html`). A route renders the whole page on a direct load and only the
  fragment on an HTMX request, so every view has a URL that loads by itself.
- htmx 2.x, vendored, never from a CDN at runtime. No JS framework. Vanilla JS only where htmx can't
  reach (drag-to-reorder: a vendored SortableJS or native drag and drop).
- Storage on the stdlib `sqlite3`, no ORM: plain SQL in `cairn/db/`, one module per aggregate.
  Migrations are numbered `.sql` files applied in order and tracked by `PRAGMA user_version`.
- The CLI and layered configuration on CmdKit: `cairn init`, `cairn serve`,
  `cairn invite --email <addr> [--admin] [--note …]`, `cairn reset --email <addr>`, `cairn backup`,
  `cairn backups` (list), `cairn restore <file>`, `cairn fixtures`. Configuration takes env vars
  (`CAIRN_*`) over a TOML file over defaults, so a container needs only env.
- argon2id passwords (`argon2-cffi`). msgspec structs at the API edge.
- pytest with Litestar's test client; ruff; one headless-browser smoke over the acceptance path (§5).

### SQLite
B16 governs; this is Ares's reading of it. Clio checks each pragma against sqlite.org's own docs
before relying on it, and may change any of them with a reason.
- **One file, one process** (B13): `/var/lib/cairn/cairn.db` on local disk, never a network
  filesystem. One app process, one worker; the scheduler (Backups) lives in it.
- **WAL** set once at init (it persists in the file). Per connection: `synchronous=NORMAL` (durable
  across app crashes in WAL; the last commits can roll back on power loss, which this app accepts),
  `busy_timeout=5000`, `foreign_keys=ON`, `temp_store=MEMORY`, a page cache sized in KiB
  (`cache_size=-32000` or so) and `mmap_size` a little above the database's expected size.
  `journal_size_limit` keeps the `-wal` file from growing without bound after a checkpoint.
- **Writes:** one writer connection behind a lock, every write transaction `BEGIN IMMEDIATE`, so a
  read that turns into a write never hits `SQLITE_BUSY` mid-transaction. Reads: a small pool with
  `query_only=ON`. Transactions short; nothing slow (password hashing, rendering) inside one.
- **Schema:** `STRICT` tables. Every table keyed by `INTEGER PRIMARY KEY` (the rowid alias), never a
  random UUID; integer ids appear in URLs. Columns `NOT NULL` with defaults wherever a value always
  exists. One representation per kind of value, stated once in the schema's header comment: instants
  as UTC ISO-8601 text or Unix integers (Clio picks one), dates as `YYYY-MM-DD` text. JSON where a
  shape varies (a field's settings), guarded by a `json_valid` check.
- **Joins and indexes:** an index on every foreign-key column; composite indexes ordered for the
  queries the views run (equality columns first, then the sort), covering where it is cheap; partial
  indexes for the hot subsets (open tasks). A test runs `EXPLAIN QUERY PLAN` over each list-view and
  My Tasks query and fails on a full scan of a large table.
- **Upkeep:** `PRAGMA optimize` when a connection closes and after each backup. Migrations are
  numbered `.sql` files tracked by `PRAGMA user_version`, each in one transaction.
- FTS5 over task titles and notes, if the spike reaches search.

### Data model
- `user` (username, display name, email, unique and stored lowercased, password hash, `is_admin`,
  disabled, `session_epoch`) · `door` (B15's links: purpose `join` | `reset`, email, user for a
  reset, token hash, code hash, tries left, admin flag, note, created by, expires, used at, revoked)
  · `api_key` (public key id, secret hash, label, last used, revoked) · `backup_run` (file, started,
  finished, bytes, ok, error).
- `team` (name, slug, colour, description) · `team_member`.
- `project` (name, emoji or icon, colour, `visibility` public | private, owner, archived) ·
  `section` (project, name, position).
- `task` (title, notes in Markdown, created by, `assignee` user, `team`, start, due date with an
  optional time, completed at, parent task for subtasks) · `task_home` (task, project, section,
  position): B7's multi-homing · `task_person` (task, user, role `involved` | `interested`): B10.
- `field` (name, type, settings), defined once in a shared library · `field_option` (label,
  colour, position) · `project_field` (project, field, position): the project's columns ·
  `task_value` (task, field, a typed value) and `task_value_option` for multi-select. Types: text,
  number (precision, optional unit), date, datetime, single select, multi select, person. A value
  belongs to the task, so a field shared by two of its projects shows one value in both.
- `project_editor` (project, user or team; exactly one set) · `comment` (task, author, body) ·
  `activity` (actor, at, target kind and id, field, before, after as JSON, via `web` | `api`),
  indexed by target and by time.
- `blob` (sha256 key, size, detected type, created) · `attachment` (target kind `project` | `task`,
  target id, kind `file` | `link`, name, type, blob for a file, URL and provider for a link, added
  by, at, trashed at), indexed by target. A blob is shared by every attachment of the same bytes.

### Visibility — B8, one rule in one function
- A user sees every public project and the private projects they own. A task is visible exactly
  when one of its homes is a visible project.
- A task's project chips show only the homes the viewer can see, so a private project's name never
  leaks into a public view.
- Seeing is not editing: B19 governs who may change what (Editing, below). Deletes are soft
  (archive, trash, restore).
- Every task has at least one home. Each user gets a private "Inbox" project at join; quick-add with
  no project lands there. Assigning a task, or giving it a team, when the assignee or a member can't
  see it shows a gentle note ("only you can see this one") rather than an error.

### Editing — B19, one rule in one function
`can_edit(user, target, action)` sits beside the visibility function. Every route calls it: the HTML
pages, the htmx fragments and `/api/v1` alike. An API key carries exactly its owner's rights, so
the MCP can do nothing its user couldn't do in the browser. Nothing can be edited that can't be
seen.
- **Project editors** of a project: its owner (the creator), the users and teams listed as its
  editors (`project_editor`), and admins.
- **The project and its structure,** only project editors: the name, colour, icon, visibility and
  archiving; sections; which custom fields it shows and their options; creating tasks in it; adding
  a task to it or removing one, and moving a task between its sections or reordering it.
- **A task's own content,** by the assignee, the members of its owning team, the project editors of
  any of its homes, and admins: title, notes, start and due, custom-field values, completing and
  reopening, subtasks (which inherit their parent's rule).
- **A task's assignments,** by the project editors of any of its homes and admins only: the
  assignee, the owning team, and the involved and interested people. An assignee can't hand a task
  off.
- **Comments:** anyone who can see the task; the author edits or deletes their own, and admins any.
- **Everyone's own:** their private projects (they are its owner), their settings, keys and
  password. Admins keep `/admin`.
- **The interface** shows only what the viewer may use. A value they can't change renders as a
  static element (no input, no popover, no hover tint or border), so at rest it looks like the
  editable one; never a disabled control, never an error after the click. Five marks say why:
  1. *The pane:* a task the viewer can't edit opens with a quiet line under its title, a small lock
     and "View only · <who can change it>" (its team, assignee, or this project's editors), so they
     know whom to ask.
  2. *Restricted rows:* where the viewer may edit the content but not the assignments, the Assignee,
     Team, People and Projects rows each carry a small lock beside the label, titled "Only project
     editors change this".
  3. *The checkbox:* a task the viewer can't complete draws its circle with a faint dotted outline
     and no hover state.
  4. *The project:* a project the viewer doesn't edit shows a small "View only" pill in its header,
     and its "+ Add task" and "+ Add section" rows are absent.
  5. *The cursor:* the default arrow over read-only values; the text or pointer cursor only where a
     click edits.
  The marks are quiet: the lock glyph in `--ink-3`, the pill in the slate tint, nothing red. A
  refused API call is a `403` that names the rule.
- **Activity log, required:** every change to a project or task is a row (who, when, the target,
  the field, from, to, and whether it came through the API). A task's detail shows its history,
  and a project editor or admin can restore a previous value from it.

### Teams and My Tasks — B9
My Tasks lists the tasks assigned to me or owned by any team I'm in. Changing a team's membership
changes everyone's My Tasks and touches no task.

### Auth — B5, B15
**Doors.** A door is a single-use way in, bound to one email: an invite (`join`) for a new person, a
reset for an existing one. Same object, same screens.
- **Making one:** in `/admin` → People, an admin types an email (and an optional note, and "admin"
  for an invite) and presses *Invite*; on an existing user's row, *Reset password*. Cairn shows the
  link (`https://cairn.lentner.io/door/<token>`) and the 8-digit code (as `1234 5678`) once, with a
  *Copy message* button that copies a short plain-text note holding both, for Geoffrey to paste into
  an email by hand. No mail is sent. The CLI does the same (`cairn invite`, `cairn reset`).
- **Secrets:** the token is 32 random bytes; the code is `secrets.randbelow(10**8)`, zero-padded.
  Both are stored only as hashes. A door expires in 7 days by default and allows 5 failed tries.
  Making a new door for an email revokes any open one for it, so "another generation" is the only
  way to a second chance. An admin can revoke a door; `/admin` lists open, used, expired and revoked
  doors.
- **Walking through:** the link opens a form asking for the email and the code. The email is compared
  case-insensitively to the door's. Any mismatch costs a try and gets the same message ("that didn't
  match"), never saying which part was wrong. On a match the door is spent at once, and the browser
  gets a short-lived (15 min) set-password step tied to it. That screen asks for a new password
  (twice), and, on an invite, a username and display name, with the email shown fixed. Submitting
  creates the user, or sets the password and bumps `session_epoch` (signing the user out
  everywhere), then signs them in.
- **Sessions:** a JWT in an `HttpOnly`, `SameSite=Lax`, `Secure` cookie (`Secure` off only on
  loopback in development), carrying the user and their `session_epoch`; CSRF protection on every
  unsafe method, the token sent in an htmx header. A signed-in user can change their own password in
  settings. Login and door forms are rate-limited per IP.
- **The API:** a user mints keys in settings: a public key id (`ck_…`) and a secret shown once and
  stored hashed. `POST /api/v1/auth/token` trades the pair for a short-lived bearer JWT, which every
  route under `/api/v1` takes. Its first consumer, later, is an MCP for Ares.
- **The first admin:** `cairn invite --email <addr> --admin` from a shell in the container prints a
  door; nothing is seeded.
- **`/admin`:** People (doors and users: make admin, disable, reset), Teams (create, members), and
  System (database size and counts, the backup list and the last run's result, *Back up now*).

### Backups — B14
- A scheduler thread starts in the app's lifespan and stops with it. Every interval (6 h by
  default, `CAIRN_BACKUP_INTERVAL`) it runs `VACUUM INTO` on its own connection to
  `/var/lib/cairn/backups/<timestamp>.db`, the timestamp UTC and sortable (`20261130T170000Z.db`).
  It writes to a `.partial` name, runs `PRAGMA quick_check` on the copy, then renames it into place.
- Retention keeps the newest N (30 by default, `CAIRN_BACKUP_KEEP`) and deletes older ones; a failed
  run deletes its partial file and keeps every good backup.
- Each run is a `backup_run` row and a log line; `/admin` → System shows the last result, and a
  failure there is plain to see. *Back up now* and `cairn backup` run the same function.
- **Moving servers** is the point: stop the old one, copy one backup to the new server as
  `/var/lib/cairn/cairn.db`, start. `cairn restore <file>` does the copy, after a `quick_check`,
  with the app stopped; `README` documents the move. The backups sit on the same volume as the
  database, so they protect against bad writes and make moves easy; an off-server copy is later work.
- **Files** (B22) live beside the database, at `/var/lib/cairn/files/<aa>/<sha256>`, written once
  and never changed. A backup is the `VACUUM INTO` copy plus that directory; a backup run checks
  that every blob the copy names is present and reports any missing. Moving servers moves the whole
  `/var/lib/cairn` volume, as before. Blobs no attachment names are removed only after 30 days, so a
  restore of a recent backup still finds them.
- The scheduler is the place for other periodic upkeep (`PRAGMA optimize`, pruning expired doors).

### Deployment — B13
- **Target:** `cairn.lentner.io`, a container on Geoffrey's DigitalOcean VPS through Coolify,
  Cloudflare in front. Geoffrey runs Coolify, DNS, Cloudflare, the VPS and the secrets.
- **What the repo ships:** a `Dockerfile` (slim Python, uv, a non-root user, one uvicorn worker,
  `VOLUME /var/lib/cairn`, a `HEALTHCHECK` on `/healthz`) and `docs/deploy.md`, the steps for
  Geoffrey: the persistent volume at `/var/lib/cairn`, exactly one replica, the env vars, the first
  admin door, a backup and restore drill.
- **Env:** `CAIRN_BASE_URL` (builds door links), `CAIRN_SECRET` (signs JWTs; the app refuses to start
  outside development without it), `CAIRN_DATA` (default `/var/lib/cairn`), and the backup settings.
  Behind Cloudflare and Coolify's proxy the app trusts forwarded headers only from the proxy, for the
  client IP the rate limits use.
- The machine Cairn is built on has no Docker, so the image is first built by Coolify. Clio checks the
  Dockerfile with what it can locally (lint, a build of the wheel, the app run from it) and says what
  it couldn't.

### Interface — B4, B6, B12
- **Three zones:** a translucent sidebar (backdrop blur, the macOS vibrancy feel); the list; a
  detail pane that slides in from the right on a row click, with the URL pushed (`/t/<id>`) and
  `Esc` to close.
- **Resizing the pane** (B21): a handle on the pane's left edge drags its width, the cursor
  `col-resize`, from about 360 px up to whatever leaves the list at least about 420 px. Double-click
  resets it. The width is kept per device (local storage) and applied before first paint, so the
  pane never jumps. The handle is a `role="separator"` with `aria-valuenow`, and the arrow keys move
  it. Wide and medium layouts only; on the phone the pane is a full-screen sheet.
- **Sidebar:** you, My Tasks, Teams; Public projects; Private projects with a small lock; each with
  its colour dot or emoji; "+ New project".
- **List:** section headers, soft and collapsible, each ending in an add-task row. Rows: a round
  checkbox, the title (edit in place), the assignee's avatar and the team's pill, the due date in
  relative words (soft red when overdue), and custom-field cells as pills. A sticky header row names
  the columns. Completed tasks are hidden behind "show completed".
- **Detail:** title; complete; assignee, team, due and start; homes as chips with their section;
  people involved and interested; custom fields; notes rendered from Markdown and edited in place;
  subtasks; comments.
- **Feel:** the system font stack (`-apple-system, BlinkMacSystemFont, …`); an 8-point spacing grid;
  radii of 10, 14 and 20; soft layered shadows; hairline separators at low contrast, no table grid;
  a palette of about twelve pastels, each with a dark-mode twin; light and dark from
  `prefers-color-scheme`. Motion of 150–250 ms, eased like a spring; completing a task fills the
  circle in the project's colour with a small bloom; the View Transitions API on pane swaps where the
  browser has it; `prefers-reduced-motion` honoured. Empty states get a friendly line and a small
  drawn shape. Focus rings soft and always visible.
- **Keys,** a stretch: `j`/`k` move, `x` completes, `n` adds, `Esc` closes.

### Responsive and installable — B18
Every template is built for both from here on; nothing is a desktop page squeezed down. Clio checks
each Apple-specific point below against WebKit's and MDN's current docs before relying on it.
- **Layout by width,** one set of templates and container-aware CSS, no separate mobile site:
  - wide (about 1100 px and up): the three zones as in Interface;
  - medium (about 720 to 1100): the sidebar collapses to a toggle; the detail pane overlays the list
    as a sheet from the right;
  - narrow (below about 720, the phone): one column. A top bar names the project, with the mark as
    the button that opens the sidebar as a slide-over drawer. The list is full width; custom-field
    columns fold into pills under each title, and the column header hides. A task opens as a
    full-screen sheet with a back control, and the URL still changes (`/t/<id>`), so the back
    gesture closes it. Quick-add is a round button at the bottom right.
- **Touch:** targets at least 44 by 44 points; nothing reachable only by hover or a key; form inputs
  at 16 px or larger, so iOS doesn't zoom on focus; drag-to-reorder by a handle, so a scroll never
  starts a drag. Swipe-to-complete on a row is stretch.
- **Safe areas:** `viewport-fit=cover`, with `env(safe-area-inset-*)` padding on the top bar, the
  drawer, sheets and the quick-add button, so nothing sits under the notch or the home indicator.
- **Installable:** a web app manifest (`name` and `short_name` "Cairn", `display: standalone`,
  `start_url` My Tasks, `scope` `/`, light and dark `theme_color`, the icons from Identity); the Apple
  tags (`apple-touch-icon`, `apple-mobile-web-app-title`, the status-bar style) and `theme-color`
  metas for both schemes. Standalone mode drops Safari's chrome, so every view carries its own way
  back.
- **Service worker, small:** it caches the static shell (CSS, vendored JS, fonts, icons) by version
  and serves an offline page when the network is gone. It never caches HTML fragments, API answers
  or anything behind sign-in. No offline editing and no push notifications in the spike.
- **Staying signed in:** an installed web app on iOS keeps its own cookies apart from Safari, so you
  sign in once inside it. The session cookie lasts 30 days and renews as it is used; a reset still
  ends every session through `session_epoch`.
- **Motion and the keyboard:** sheets and the drawer slide with the same spring; the on-screen
  keyboard never covers the field being typed in (`interactive-widget` in the viewport meta, or the
  visual viewport).

### Attachments — B22
A task or a project carries attachments of two kinds, in one list: **files** Cairn stores, and
**links** to things kept elsewhere, chiefly the conference's Google Drive. No editor, no sync.
- **Where:** an Attachments section in the task pane, under the notes; on a project, a paperclip in
  the header opens its attachments as a sheet. A task row shows a paperclip with a count when it
  has any. On wide layouts a file dropped on the pane uploads it; everywhere, *Attach file* opens
  the system picker (the phone gets Files and Photos) and *Add link* takes a URL and an optional
  name.
- **Two icons on each:** the origin (a small tray for stored, a chain link for remote) and what it
  is: PDF, table (CSV, TSV, spreadsheet), Markdown, text or code, image, slides, archive, generic.
  A link to a known provider shows that provider's mark instead, read from the host and path:
  Google Docs, Sheets, Slides and Drive (folder or file), GitHub, Box, Dropbox, OneDrive and
  SharePoint, Zoom, Overleaf. Marks are vendored monochrome glyphs from an open-licence set (Simple
  Icons, CC0), tinted to the theme. A link ending in a known extension (`.pdf`, `.csv`) shows that
  type; anything else a globe. Cairn never fetches a link: no unfurling, no remote favicons.
- **Viewers,** in the pane's sheet, read-only, with *Download* and *Open in new tab* beside each:
  - PDF: the browser's own viewer in a sandboxed frame; on the phone it opens in a new tab, where
    iOS shows every page;
  - CSV and TSV: the first 1,000 rows as a soft table with a sticky header and the total row count;
  - Markdown: two tabs, rendered and source; source is syntax-highlighted;
  - text and code (`.txt`, `.json`, `.yaml`, `.toml`, `.py`, `.sh`, `.log` and the like):
    syntax-highlighted on the server with Pygments, light and dark themes from the stylesheet's
    tokens, the first 2 MB;
  - images (PNG, JPEG, GIF, WebP): inline;
  - anything else: its icon, name, size and *Download*.
- **Safety:** files are served by the app after the visibility check, with `X-Content-Type-Options:
  nosniff`, a type Cairn detected rather than the one the browser sent, and `attachment` disposition
  for every type the app doesn't view. HTML and SVG are never served inline. Uploads stream to disk
  and stop at a size cap (`CAIRN_MAX_UPLOAD`, 25 MB by default; Cloudflare in front refuses bodies
  over 100 MB anyway). Names are display text only; nothing on disk is named from user input.
- **Who:** anyone who can see a task or project can view and download its attachments. Adding,
  renaming and trashing follow `can_edit`: a task's attachments by whoever may edit its content, a
  project's by its editors. Trash is soft and restorable, and every add, rename and trash is in the
  activity log.
- **API and MCP:** `/api/v1` lists attachments, adds a link, uploads a file (multipart) and
  downloads one. The MCP gains `list_attachments` and `add_link`, so Ares can file a Drive link on
  a task.
- **Not in the spike:** a Google Drive integration (no OAuth, picker or permission sync; Drive's own
  sharing governs who can open a link), previews for Office files, versioning, virus scanning.

### Identity — B17
Study 2 is the spec; its SVG masters and the generator that drew them were kept outside the
repo. Copy the artwork into the repo; never the generator.
- **Mark:** direction A, Pebbles, from the `A-pebbles` masters, with each stone its own element
  (classes `base`, `mid`, `cap`) so CSS can colour and move them. Tokens: `--stone-1`, `--stone-2`,
  `--capstone` in light and dark (study 2, page 8).
- **Capstone in the project's colour:** wherever the mark sits beside a project (the sidebar header,
  an empty project), `.cap` fills with `var(--tint-dot, var(--capstone))`; elsewhere it is coral.
- **Wordmark:** lowercase `cairn`, weight 800, tracking −0.01em, `--font-brand: ui-rounded,
  "Nunito", var(--font)`. Nunito (OFL) is vendored as woff2, weight 800 only, with its licence file.
- **Icons:** the favicon set from the 16 and 32 px masters, an SVG favicon that switches
  palettes with `prefers-color-scheme`, a 180 px `apple-touch-icon` on the light tile, and manifest
  icons at 192 and 512 px plus a maskable one (study 2, page 6).
- **Motion, one component** (`components/cairn_motion` or the like), reusable wherever a later
  design wants it:
  - *settle:* the capstone drops onto the stack (study 2, page 8: lift, fall, contact with a 6 %
    squash, rebound, rest; about 260 ms on `--spring`);
  - *cascade:* the whole stack drops in succession, base first, then middle, then capstone, each a
    settle staggered about 90 ms, "like a deck of cards getting shuffled";
  - *loading:* cascade, hold about 400 ms, the stones lift away top-first and fade, repeat. It
    replaces any spinner, and htmx's indicator class shows it on requests slower than about 300 ms.
  - Where it plays at first: loading, the empty project's stack, and *Back up now*; completing a
    task plays settle on the sidebar mark. Anywhere else waits for a later design.
  - With `prefers-reduced-motion`, settle and cascade show the final state, and loading becomes a
    slow opacity pulse.
- **Open, not built:** progress cairns in the sidebar (study 2, page 7), until Geoffrey rules them.

## 4. Out of the spike
Running the deploy (Coolify, DNS, Cloudflare, the VPS, secrets): Geoffrey's, from the artifacts
above. Sending email and notifications (Geoffrey sends door links by hand); board, calendar and
timeline views; import from Asana; dependencies; recurring tasks;
off-server backups.

## 5. Done when
The headless smoke runs this path on fixtures, and every step passes:
1. `cairn init`; a first admin through a door made by `cairn invite --admin`. The admin makes a door
   for a second email in `/admin`. The second person opens the link: the wrong code, then another
   email, each costs a try with the same message; the right email and code lead to the set-password
   screen, and they join. The spent link refuses a second use.
2. The admin makes a public and a private project, sections in each, and a team holding the second
   user.
3. A task homed in both projects, owned by the team, with one person involved and one interested.
4. One custom field of each type, added to the public project and edited in the list.
5. The second user sees the public project and the task, with only the public chip; never the
   private project. The task is in their My Tasks through the team.
6. The admin removes them from the team; the task leaves their My Tasks and no task changed.
7. The second user mints an API key, trades it for a token, and lists the public project's tasks
   through `/api/v1`.
8. The admin makes a reset door for the second user; walking it sets a new password and signs out
   their old session; the old password fails.
9. *Back up now* writes a `<timestamp>.db` that passes `quick_check`; `cairn restore` of it into a
   fresh data directory serves the same projects and tasks.
10. At a phone viewport (393 × 852, touch on): sign in, open the drawer, switch projects, open a
   task as a sheet and close it with the back control, complete a task, and quick-add one. The
   manifest parses, its icons load, and the service worker registers and serves the offline page.
11. Scoped editing, through the browser and through `/api/v1` alike: the second user, who is
    not a project editor, sees the public project but can't rename it, add a section or create a
    task in it; can change the title, a custom field and completion of the task their team owns;
    can't change its assignee, its team or its homes; can't edit a task owned by no one they belong
    to; and can comment. Each refusal is the same in both paths, and the task's history shows who
    changed what. The view-only marks show where the rule says (the pane line, the row locks, the
    dotted checkbox, the project pill) and vanish once the admin makes the team a project editor,
    when the refused edits then succeed.
12. Attachments: on a task, upload a PDF, a CSV, a Markdown file and a PNG, and add a Google Sheets
    link and an unknown link; each shows its origin and type or provider icon, and each viewer
    opens. An HTML upload downloads rather than renders. A non-editor can view and download but not
    add or trash. A backup's copy names every blob, and the blobs are present. Drag the pane wider,
    reload, and it keeps its width.

*Added in the build, with B20:* 13. The MCP: FastMCP's own client connects to `/mcp` with a key
minted in the browser, lists the tools, reads My Tasks, and creates and completes a task, under the
same visibility and `can_edit` rules as `/api/v1`; a wrong secret is refused.

Fixtures use made-up people and a made-up committee: no real names or addresses in the repo.
