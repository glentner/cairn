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

In order, top first. Column widths, task dependencies and milestones keep the maintainer's order
of 2026-12-02. Two fixes that touch the same list sit after the widths: keeping the project
header in view, found while building the sideways scroll, and the due date's place in a row.
After them come gaps in what Cairn and its tests already do.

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

### Put the due date first in a row's fields

*Appetite: small*

On a phone a row's fields wrap onto one line, and the due date comes after the assignee and the
team, so it sits in a different place on every row. Draw the due date first, at every width.

**Seed:** [`issues/row-meta-order.md`](issues/row-meta-order.md)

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

### Two backups in the same second each get their own file

*Appetite: small*

Two backup runs that start in the same second without a bucket pick one name and write one
partial file, and the second fails. Each should end with a good backup, or wait for the first.

**Seed:** [`issues/backup-same-second-race.md`](issues/backup-same-second-race.md)

### Restore logging after a test that builds the app

*Appetite: small*

A test that builds the app or runs the CLI in-process under `capsys` leaves later tests logging
into a closed stream, and drops `caplog`'s handler. One shared fixture should put logging back.

**Seed:** [`issues/test-app-logging-capsys.md`](issues/test-app-logging-capsys.md)

### A smoke server slow to stop doesn't fail the step

*Appetite: small*

A `cairn serve` that takes more than 10 s to stop raises from the smoke helper's cleanup and hides
the step's own result. Kill it, log it, and report the step's own outcome.

**Seed:** [`issues/smoke-serve-teardown.md`](issues/smoke-serve-teardown.md)

### The palette's smoke step waits for focus to come back

*Appetite: small*

Step 17 reads focus once right after closing the palette, and CI has failed on it twice when the
page put focus back a moment later. Wait for focus instead, wherever a browser step reads it.

**Seed:** [`issues/palette-focus-race.md`](issues/palette-focus-race.md)

## Part II: next

Features a team will want soon, most of them small.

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

### Reorder a list's columns, for the project and for yourself

*Appetite: medium*

Only a field's column can move, one place at a time, and its order is everyone's. Any column after
the task should move, by drag or by key: an editor's order is the project's default, and each
person may keep their own, as with sort and grouping.

**Seed:** [`issues/column-order.md`](issues/column-order.md)

### Put one column of a project's default view back to its starting width

*Appetite: small*

Once an editor makes their column widths the project's view, a column can't go back to the width
Cairn computes from what it holds: a double-click falls back to the project's width, and making
the view again stores it. An editor should be able to take one column out of the project's
default.

**Seed:** [`issues/project-default-width-clear.md`](issues/project-default-width-clear.md)

## Part III: later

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

### Recent items and quick actions in the empty palette

*Appetite: small*

The palette opens with a hint and nothing to pick. It could offer what a person opened recently,
quick actions, or both; shaping chooses.

**Seed:** [`issues/palette-recent-items.md`](issues/palette-recent-items.md)

### Keep attachments' bytes in the bucket, not on the disk

*Appetite: big*

With a bucket set, attachments' bytes still fill the server's disk, and the bucket holds only
copies. Move uploads and downloads to the bucket, and move the files already on a disk there.

**Seed:** [`issues/attachments-in-bucket.md`](issues/attachments-in-bucket.md)

### A spike: make the list's redraw cheaper

*Waits on: the first multi-site deployment · Appetite: small*

Every change answers with the whole list, at about 2.3 KB and 0.1 ms per row. Measure which cuts
buy the most without the server guessing again what the page shows.

**Seed:** [`issues/redraw-efficiency.md`](issues/redraw-efficiency.md)

## Part IV: not scheduled

Views and tools the maintainer named on 2026-12-02, to build once the work above has landed.
Not yet ordered.

### A menu of your other Cairn sites

*Appetite: small*

Someone on several Cairn sites can't get from one to another inside Cairn. The account menu
lists their other sites by name, as links to each.

**Seed:** [`issues/site-switcher.md`](issues/site-switcher.md)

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
- **The token-limit guard sees state on slotted objects**: *declined (2026-12-02)*. Test-only
  hardening against a constructed fault: Cairn has no slotted class, and the code the guard
  checks is correct. **Seed:**
  [`issues/token-limit-walk-slots.md`](issues/token-limit-walk-slots.md)
- **Pin that the limiter counts each key's tries under one lock**: *declined (2026-12-02)*.
  Test-only hardening against a constructed fault: `allow()` holds its lock as it should.
  **Seed:** [`issues/rate-limit-lock-unpinned.md`](issues/rate-limit-lock-unpinned.md)
