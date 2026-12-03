# Cairn Roadmap

Cairn 0.1.0 is the spike: built in one day on 2026-11-30 from the design frozen at
[`spec/spike-0.1.0/DESIGN.md`](spec/spike-0.1.0/DESIGN.md), its §5 smoke green in Chromium, and in
use by its first team, a conference's organisers, on one server. What follows is what is left:
what the spike left open, and what its first team has asked for since.

This is a **forward-looking index, not an implementation plan.** Each entry states a problem and
the intention behind solving it; the *how* belongs to the plan step. The load-bearing rules live in
[`AGENTS.md`](AGENTS.md) § Invariants, which stays ground truth.

Each entry's **Seed** points at an [`issues/{slug}.md`](issues/) file with the evidence. Seeds are
**candidates, not contracts**: `code cairn feature` promotes one into `spec/{slug}/GOAL.md`, and
that is where appetite, non-goals and R-IDs are negotiated. The `status:` field on each seed is the
guard (`unshaped`, `shaped`, `adopted:{slug}`; `declined` and `accepted-behaviour` close a question
and are listed under *Settled questions*).

## Part I: now

In order, top first. The first eight are the maintainer's order of 2026-12-02, with the header
fix found while building the sideways scroll placed after the column widths; after them come
gaps in what Cairn already does.

### Space the project dialog's labels

*Appetite: small*

In the new-project and settings dialog, "Who can see it" sits on its switch's background and
"Colour" crowds the emoji box. Each label should sit above its control with the dialog's usual gap.

**Seed:** [`issues/project-dialog-spacing.md`](issues/project-dialog-spacing.md)

### Run Cairn without a container: an example systemd unit

*Appetite: small*

A site that runs Cairn on its own Linux host, behind its own reverse proxy, gets a commented
example unit and a short section in `docs/deploy.md` saying what it assumes. The shared sections
(settings, the first admin, backups) apply to both setups as written.

**Seed:** [`issues/deploy-systemd.md`](issues/deploy-systemd.md)

### Name and colour each site, so installed copies can be told apart

*Appetite: small*

Several Cairn sites installed as apps all look alike: the same icon, all named "Cairn". An
operator sets a site's name and one of Cairn's twelve colours, and the app's name, the tab's
title, the sidebar and the icon's capstone carry them. Unset, a site looks as today.

**Seed:** [`issues/site-identity.md`](issues/site-identity.md) · *status: adopted:site-identity*

### Let the list scroll sideways, with columns sized to their content

*Appetite: small*

When a project's columns need more room than the screen has, the list scrolls sideways with the
task column pinned. Each column starts as wide as its longest label, up to a cap. Phones are
unchanged.

**Seed:** [`issues/list-wide-columns.md`](issues/list-wide-columns.md)

### Drag list columns to the width you want

*Appetite: big*

Drag a column name's edge to set its width. Widths are kept like sort and group-by: a project
default that editors set, and each person's own, which follows them from device to device.

**Seed:** [`issues/list-column-widths.md`](issues/list-column-widths.md)

### Keep the project header in view when the list scrolls sideways

*Appetite: small*

A project's list wider than its view scrolls sideways, and the project header (its name, sharing,
the list's controls) scrolls off with it. The header should stay where it is.

**Seed:** [`issues/list-header-scrolls-off.md`](issues/list-header-scrolls-off.md)

### Redraw the list after an edit, instead of routing rows by hand

*Appetite: medium*

An edit's answer redraws the region the person is looking at, with the same code that draws the
page, and morphs it in. What you see after an edit is what a reload would show. This retires
hand-routed row updates and their console errors before dependencies and milestones put one
task in several places.

**Seed:** [`issues/list-region-refresh.md`](issues/list-region-refresh.md)

### Tasks that block other tasks

*Appetite: big*

A team's work has an order, and Cairn has no way to say so. Each task names the tasks it waits on,
and its pane shows what blocks it and what it blocks, with each one's state.

**Seed:** [`issues/task-dependencies.md`](issues/task-dependencies.md)

### Milestones: the bookends of a project's plan

*Waits on: task dependencies · Appetite: big*

A plan's gates can only be written as ordinary tasks. A milestone is drawn as a diamond, is reached
when the work that leads to it is done, and shows how much of that work is.

**Seed:** [`issues/milestones.md`](issues/milestones.md)

### Keep attachments and backup copies in object storage

*Appetite: big*

Optional S3-compatible storage. With a bucket, attachments live there and each good backup is also
copied there, so rotated-out backups survive; without one, nothing changes.

**Seed:** [`issues/object-storage.md`](issues/object-storage.md)

### Run the smoke in WebKit, and check touch and the iPhone install

*Appetite: small*

Only Chromium has run the smoke; touch reorder and the home-screen install have never been tried.

**Seed:** [`issues/safari-and-touch.md`](issues/safari-and-touch.md)

### Settle the pane's editing rights before rendering

*Appetite: small*

The task pane, comments, attachments, the project form and the field picker still ask the
editing rule as they render. Their targets don't grow with a list, but they are reads in a
template.

**Seed:** [`issues/pane-rights-before-render.md`](issues/pane-rights-before-render.md)

### The token-limit guard sees state on slotted objects

*Appetite: small*

A count kept on a `slots=True` object of Cairn's own class has no `__dict__`, so the in-memory
guard doesn't walk into it.

**Seed:** [`issues/token-limit-walk-slots.md`](issues/token-limit-walk-slots.md)

### Pin `/mcp`'s limit by its stated numbers

*Appetite: small*

`/mcp`'s limit tests read their numbers from the limiter itself and fake a second address, so a
change to its twenty, its window or its key would pass the suite.

**Seed:** [`issues/mcp-limit-literal-coverage.md`](issues/mcp-limit-literal-coverage.md)

### Pin that the limiter counts each key's tries under one lock

*Appetite: small*

The suite passes with `allow()`'s lock replaced by one that excludes nothing, so losing it would
go unnoticed; without it, a burst could get one try past a limit.

**Seed:** [`issues/rate-limit-lock-unpinned.md`](issues/rate-limit-lock-unpinned.md)

### Key every same-named field the same way in `field_ids`

*Appetite: small*

A task showing two fields of one name lists the first by its bare name, which writes refuse as
ambiguous. Key them all as `Name #<id>`.

**Seed:** [`issues/field-ids-shared-names.md`](issues/field-ids-shared-names.md)

### Keep the backup taken before a migration

*Appetite: small*

The backup `migrate.py` takes before migrating sits beside the scheduled ones, and retention
deletes it after `backup_keep` newer runs, though § Invariants § 3 says to keep it.

**Seed:** [`issues/migration-backup-kept.md`](issues/migration-backup-kept.md)

### Refuse, don't fail on, ids that only look like digits

*Appetite: small*

Text like `"²"` or 5000 digits passes `isdigit()` and then breaks `int()`. Custom-field values
refuse it now; a number's places, a task's assignee and owning team, a few routes and the MCP's
ids still answer 500 where they should refuse it.

**Seed:** [`issues/field-value-id-parse.md`](issues/field-value-id-parse.md)

### Keep the list's URL when a row is edited in place

*Appetite: small*

Renaming or ticking a task in its row pushes the task's URL, so a reload opens its pane instead
of the list.

**Seed:** [`issues/row-controls-push-url.md`](issues/row-controls-push-url.md)

### A time budget for every search

*Appetite: small*

A few queries of common words still pass search's 200 ms bound, and each review has found a new
one. A search past its budget stops and answers what it has, marked incomplete.

**Seed:** [`issues/search-time-budget.md`](issues/search-time-budget.md)

### Keep the "Add a field" button's touch target to itself

*Appetite: small*

By touch the head's "+" grows to 44 px in a 28 px track and fills the gap where the last column's
menu ring already reaches, so a tap on its edge can open that menu instead.

**Seed:** [`issues/add-field-touch-target.md`](issues/add-field-touch-target.md)

### End a long team name in an ellipsis

*Appetite: small*

A team field's pill cuts a long name off mid-letter, with no ellipsis: pills are flex boxes, which
`text-overflow` ignores. Other pills may share it.

**Seed:** [`issues/team-pill-ellipsis.md`](issues/team-pill-ellipsis.md)

- 2026-12-02: a field value's pills, in a list cell and in the pane, now end in an ellipsis; the
  row's owning-team pill in a wide view still clips.

### Bring a focused cell out from under the pinned task column

*Appetite: small*

Shift-tabbing back through a list scrolled sideways can leave focus on a cell under the pinned task
column. A `scroll-padding-inline-start` fixes it once the task column has a width of its own, so
the column-widths cycle takes it on as a must-fix.

**Seed:** [`issues/list-wide-columns-focus-under-pin.md`](issues/list-wide-columns-focus-under-pin.md)

### Fail the browser smoke on a logged console error

*Appetite: small*

The smoke's steps fail on an uncaught page error but not on a `console.error`, so a swap error the
page survives passes unseen. Every step should fail on either. The list-redraw cycle may take it on.

**Seed:** [`issues/smoke-console-error.md`](issues/smoke-console-error.md)

## Part II: next

Small features a team will want soon.

### A project's history on screen

*Appetite: small*

A project's changes are logged but can't be read anywhere.

**Seed:** [`issues/project-history.md`](issues/project-history.md)

### Archive a custom field

*Appetite: small*

Options can be archived, fields can't; the shared library only grows.

**Seed:** [`issues/archive-fields.md`](issues/archive-fields.md)

### Keyboard shortcuts in the list

*Appetite: small*

The design's keys work (`j`/`k`, `x`, `n`, Enter, Esc), but nothing shows them, and only `j`, `k`
and Esc are pinned by a browser test. Subtask rows and folds have no keys yet.

**Seed:** [`issues/keyboard-shortcuts.md`](issues/keyboard-shortcuts.md)

### Progress cairns in the sidebar

*Waits on: the maintainer's ruling · Appetite: small*

Identity study 2's tiny per-project stacks.

**Seed:** [`issues/progress-cairns.md`](issues/progress-cairns.md)

### A designer's redraw of the three stones

*Waits on: a designer · Appetite: small*

The mark's stones are generated; study 2 asks for a human redraw before Cairn is shown widely.

**Seed:** [`issues/designer-redraw.md`](issues/designer-redraw.md)

### Reload a pane on the page it was opened from

*Appetite: small*

A task opened from a team's or a person's page reloads as My Tasks, and one opened from a
project that isn't its first home reloads in that first project.

**Seed:** [`issues/pane-reload-from-team-page.md`](issues/pane-reload-from-team-page.md)

## Part III: later

### A search palette, and a page for each person

*Appetite: big*

Cmd+K (Ctrl+K), and a control on the phone, open one box over the search; a person result opens
a new page for that person.

**Seed:** [`issues/search-palette.md`](issues/search-palette.md) · *status: adopted:search-palette*

### Search time that doesn't grow with hidden matches

*Appetite: big*

A word with thousands of hidden matches answers measurably slower; the maintainer decides
whether that matters.

**Seed:** [`issues/search-timing.md`](issues/search-timing.md)

### Search's excerpts fold words as the index does

*Appetite: small*

An excerpt finds the matching word by a fold of its own, which reads `ß` as `ss` and drops Greek
accents where the index doesn't, so it can show the wrong window of text.

**Seed:** [`issues/search-excerpt-fold.md`](issues/search-excerpt-fold.md)

### Search ignores the accents of every script

*Appetite: big*

Search ignores only the accents of Latin script, the ones its index folds: `σισ` doesn't find
"Σίσυφος". Folding every script's marks needs a different tokenizer and a rebuilt index.

**Seed:** [`issues/search-non-latin-accents.md`](issues/search-non-latin-accents.md)

### The palette on a signed-in person's error pages

*Appetite: small*

A stale link loaded directly lands a signed-in person on a bare 403 or 404 page, with no Search
control and no Cmd+K (Ctrl+K); decide whether that page offers the palette or stays bare.

**Seed:** [`issues/palette-on-error-pages.md`](issues/palette-on-error-pages.md)

### Keep attachments' bytes in the bucket, not on the disk

*Appetite: big*

With a bucket set, attachments' bytes still fill the server's disk, and the bucket holds only
copies. Move uploads and downloads to the bucket, and move the files already on a disk there.

**Seed:** [`issues/attachments-in-bucket.md`](issues/attachments-in-bucket.md)

## Part IV: not scheduled

Views and tools the maintainer named on 2026-12-02, to build once the work above has landed.
Not yet ordered.

### A board view of a project, beside the list

*Appetite: big*

Some people plan in columns. A Board view beside the list lays out a card per task by section or by
a column's values, and dragging a card to another column sets that value.

**Seed:** [`issues/board-view.md`](issues/board-view.md)

### A graph view to wire dependencies and plan dates

*Waits on: task dependencies and milestones · Appetite: big*

A list shows a plan's shape one task at a time. A Graph view lays tasks and milestones out along
time; drawing an arrow adds a dependency, and dragging a node moves its due date.

**Seed:** [`issues/graph-view.md`](issues/graph-view.md)

### A spike: `cairn-tui`, Cairn in the terminal

*Appetite: big*

People who work in a terminal, often over SSH, have to leave it to work their tasks. A Textual app
over `/api/v1` does as much of the web interface as text can, and its report says what a real cycle
would take.

**Seed:** [`issues/cairn-tui.md`](issues/cairn-tui.md)

### A spike: `cairn` becomes the API client, the server's tool `cairn-server`

*Appetite: big*

Scripting your own work against a Cairn server means `curl` and JSON by hand. `cairn` becomes a
client for `/api/v1`, and today's admin tool is renamed, a break for operators that shaping
settles.

**Seed:** [`issues/cli-api-client.md`](issues/cli-api-client.md)

## Settled questions

- **Colours for browsers without `light-dark()`**: *declined (2026-12-01)*. Releases from before
  early 2024 show an uncoloured page; current Chrome, Firefox and Safari are fine. Cairn doesn't
  chase older browsers; a report from someone using one reopens it. **Seed:**
  [`issues/light-dark-fallback.md`](issues/light-dark-fallback.md)
