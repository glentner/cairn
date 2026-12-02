# Cairn Roadmap

Cairn 0.1.0 is the spike: built in one day on 2026-11-30 from the design frozen at
[`spec/spike-0.1.0/DESIGN.md`](spec/spike-0.1.0/DESIGN.md), its §5 smoke green in Chromium, and in
use by its first team, a conference's organisers, on one server. What follows is what the spike left open.

This is a **forward-looking index, not an implementation plan.** Each entry states a problem and
the intention behind solving it; the *how* belongs to the plan step. The load-bearing rules live in
[`AGENTS.md`](AGENTS.md) § Invariants, which stays ground truth.

Each entry's **Seed** points at an [`issues/{slug}.md`](issues/) file with the evidence. Seeds are
**candidates, not contracts**: `code cairn feature` promotes one into `spec/{slug}/GOAL.md`, and
that is where appetite, non-goals and R-IDs are negotiated. The `status:` field on each seed is the
guard (`unshaped`, `shaped`, `adopted:{slug}`; `declined` and `accepted-behaviour` close a question
and are listed under *Settled questions*).

## Part I: now

Gaps in what 0.1.0 already does.

### Run the smoke in WebKit, and check touch and the iPhone install

*Appetite: small*

Only Chromium has run the smoke; touch reorder and the home-screen install have never been tried.

**Seed:** [`issues/safari-and-touch.md`](issues/safari-and-touch.md)

### Log changes to the shared field library

*Appetite: small*

Renaming a field or its options changes every project that shows it, with no record of who did it.

**Seed:** [`issues/field-library-activity.md`](issues/field-library-activity.md)

### Custom fields through the MCP and `/api/v1`

*Appetite: big*

A model can make tasks over the MCP but can't create a field, show it on a project, list fields,
or set a task's values.

**Seed:** [`issues/mcp-field-tools.md`](issues/mcp-field-tools.md)

### Settle editing rights before rendering

*Appetite: small*

Templates ask the editing rule per row, each a SQLite read during render. Ask once per page.

**Seed:** [`issues/rights-before-render.md`](issues/rights-before-render.md)

### Settle the pane's editing rights before rendering

*Appetite: small*

The task pane, comments, attachments, the project form and the field picker still ask the
editing rule as they render. Their targets don't grow with a list, but they are reads in a
template.

**Seed:** [`issues/pane-rights-before-render.md`](issues/pane-rights-before-render.md)

### Pin that the token exchange has no per-key-id limit, at any size

*Appetite: small*

The suite rules out a per-key-id limit at the exchange only up to the number of wrong tries it
sends; one sized above twenty would pass unnoticed.

**Seed:** [`issues/token-exchange-key-id-limit-coverage.md`](issues/token-exchange-key-id-limit-coverage.md)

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

### Drop the limiter's unused `blocked()`

*Appetite: small*

`RateLimit.blocked()` has no callers, and its docstring describes `/mcp` as it no longer works.

**Seed:** [`issues/rate-limit-blocked-unused.md`](issues/rate-limit-blocked-unused.md)

### Let a number field's unit be cleared

*Appetite: small*

Emptying a number field's unit in its dialog saves nothing: the old unit stays, with no error.

**Seed:** [`issues/field-unit-clear.md`](issues/field-unit-clear.md)

### Key every same-named field the same way in `field_ids`

*Appetite: small*

A task showing two fields of one name lists the first by its bare name, which writes refuse as
ambiguous. Key them all as `Name #<id>`.

**Seed:** [`issues/field-ids-shared-names.md`](issues/field-ids-shared-names.md)

### A custom field that holds a team

*Appetite: big*

A field type `team` beside `person`: one team, shown as its pill, apart from the owning team.

**Seed:** [`issues/team-field.md`](issues/team-field.md) · *status: adopted:team-field*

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

### Sort the list, and remember each person's view

*Appetite: big*

The list shows only its dragged order. Sort it by due date or any field, per view, with a
project default its editors set and a per-person choice kept on the server.

**Seed:** [`issues/list-sort.md`](issues/list-sort.md)

### Groups inside sections, as collapsible swim lanes

*Appetite: big*

A section can't be split by who does the work, which team owns it, or a stage field, and folded
sections live only in one browser.

**Seed:** [`issues/section-groups.md`](issues/section-groups.md)

### Group a list by a team field

*Appetite: small*

A team column can't be a list's grouping yet: the team field type and grouping land in separate
cycles, and the second of them adds it.

**Seed:** [`issues/group-by-team-field.md`](issues/group-by-team-field.md)

### Subtasks that expand in the list

*Appetite: big*

A task's subtasks can be seen and changed only one at a time in the pane; expand them in place as
full, editable rows.

**Seed:** [`issues/subtask-rows.md`](issues/subtask-rows.md)

### Keep the list's URL when a row is edited in place

*Appetite: small*

Renaming or ticking a task in its row pushes the task's URL, so a reload opens its pane instead
of the list.

**Seed:** [`issues/row-controls-push-url.md`](issues/row-controls-push-url.md)

### Redraw the list after an edit, instead of routing rows by hand

*Appetite: medium*

An edit's answer redraws the region the person is looking at, with the same code that draws the
page, and morphs it in. What you see after an edit is what a reload would show. This retires
hand-routed row updates and their console errors before dependencies and milestones put one
task in several places.

**Seed:** [`issues/list-region-refresh.md`](issues/list-region-refresh.md)

### A time budget for every search

*Appetite: small*

A few queries of common words still pass search's 200 ms bound, and each review has found a new
one. A search past its budget stops and answers what it has, marked incomplete.

**Seed:** [`issues/search-time-budget.md`](issues/search-time-budget.md)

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

`j`/`k`, `x`, `n`: the design's stretch keys.

**Seed:** [`issues/keyboard-shortcuts.md`](issues/keyboard-shortcuts.md)

### Progress cairns in the sidebar

*Waits on: the maintainer's ruling · Appetite: small*

Identity study 2's tiny per-project stacks.

**Seed:** [`issues/progress-cairns.md`](issues/progress-cairns.md)

### A designer's redraw of the three stones

*Waits on: a designer · Appetite: small*

The mark's stones are generated; study 2 asks for a human redraw before Cairn is shown widely.

**Seed:** [`issues/designer-redraw.md`](issues/designer-redraw.md)

## Part III: later

### Copy backups off the server

*Appetite: big*

Backups share the database's disk. Send each good one, with its attachment bytes, somewhere else.

**Seed:** [`issues/off-server-backups.md`](issues/off-server-backups.md)

### Search everything: the index, `/api/v1` and the MCP

*Appetite: big*

FTS5 over titles and notes, filtered by the visibility rule.

**Seed:** [`issues/search.md`](issues/search.md)

### A search palette, and a page for each person

*Appetite: big*

Cmd+K (Ctrl+K), and a control on the phone, open one box over the search; a person result opens
a new page for that person.

**Seed:** [`issues/search-palette.md`](issues/search-palette.md)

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

## Settled questions

- **Colours for browsers without `light-dark()`**: *declined (2026-12-01)*. Releases from before
  early 2024 show an uncoloured page; current Chrome, Firefox and Safari are fine. Cairn doesn't
  chase older browsers; a report from someone using one reopens it. **Seed:**
  [`issues/light-dark-fallback.md`](issues/light-dark-fallback.md)
