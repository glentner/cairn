# PLAN — Let the list scroll sideways, with the task column pinned and columns sized to their content

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean path (`appetite: small`): no
> `research/`; the two probes it rests on are in § 4.

## 1. Summary

Two changes to a project's list, and nothing else. The server gives each field column a starting
width from what it holds: a fixed width for dates, numbers and text as today, and for a column of
labels the width of its longest label, estimated from its length, between a floor and a cap
(`fields.widths`). The page then lets the list fill its view and, when its columns need more, pins
every line's task-column part at the view's left edge while the rest scrolls under it: rows and the
column names through one sticky subgrid (`.list__task`), and the full-width lines (section and
lane heads, add rows) by sticking them, no wider than the view. Two phases: the widths, then the
pinned, uncapped list with its smoke step.

## 2. Design

### The widths (`src/cairn/db/fields.py`, `routes/projects.py`, `projects/list.html`)

- `fields.widths(conn, columns) -> dict[int, int]`: each column's starting width in px, by field
  id. Dates, date-times, numbers and text keep today's numbers (`WIDTHS`, now only those four
  types: 104, 140, 92, 152) (R3). A single select, a multi select, a team or a person column is
  `clamp(FLOOR, chrome + the estimated width of its widest label, CAP)` (R2), over every label it
  can hold:
  - a select: the longest of its options' labels, archived ones too (a task can still hold one);
  - a team: the longest team name (every team can be held; teams are never archived);
  - a person: the longest first name of any person, since the row shows `display_name`'s first
    word and keeps the full name for its tooltip.

  A label's width is estimated as 8.5 px for each capital or digit and 7.2 px for every other
  character, which covers every 12 px pill label and 13 px name measured (§ 4), all-capitals
  imports included. `chrome` is what the cell draws around the text: a pill's padding and the
  pick button's, with 4 px to spare (26 px); for a multi select also room for its "+N" pill or a
  sliver of a second (60 px); for a person the small avatar and its gap (36 px). FLOOR is
  104 px, the narrowest column on `main` (a date), so a column's name and menu still fit;
  CAP is 240 px. A column with no labels yet takes the floor.
- One statement per kind present, never per column: every select column's labels in one query
  over `json_each`, the team names in one, the people's names in one (read only when the project
  has a column of that kind). The page's reads stay constant in the number of columns.
- `Field.width` goes. `list_context` adds `widths`; `projects/list.html` builds `--field-cols` and
  `--fields-w` from it, as it builds them from `Field.width` today. This is the seam the next
  cycle (draggable widths) composes into: its saved widths override these defaults key by key.
- **The full label on hover and to a screen reader** (R2). Every pill and name already carries
  its full text as `title`. The editable cell's pick button is named `"<field>: choose"` today,
  which hides its value from a screen reader; it becomes `"<field>: <labels>"` (every label of a
  multi select, the full name of a person), keeping `"<field>: choose"` while empty. The view-only
  cell is plain text and already reads in full. The smoke step 14 locator that finds a picker by
  its `": choose"` name matches the prefix instead.

### The pinned, uncapped list (`static/css/cairn.css`, `components/task_row.html`, `projects/list.html`)

- **No cap** (R4). `.list` loses `max-width: 1080px`, so every list fills its view: a project's,
  My Tasks and a team's page alike (the GOAL's non-goal lets them share it, and one rule is the
  simpler code). A project's list keeps today's floor for its title, now for every project list
  and only from 720 px (the phone has no floor, as today): `min-width: calc(580px +
  var(--fields-w, 0px))` (and the chevron column's share). With that, `.list--fields` has nothing
  left to say and goes, from the template and the stylesheet.
- **The task column is one sticky subgrid** (R1). In `components/task_row.html` the grip, the
  lead cell, the checkbox and the name are wrapped in `<span class="list__task">`; the head's first
  four cells likewise, in `projects/list.html`. Every `--cols` names the line after the title,
  `[task-end]`, and the wrapper is `grid-column: 1 / task-end; grid-template-columns: subgrid`,
  so its cells sit in the same tracks as today, with or without the chevron's column, in a project
  or in My Tasks. All five `--cols` declarations carry the line name, and a unit test reads the
  stylesheet to hold them to it. From 720 px the wrapper is `position: sticky; left: calc(-2px -
  var(--s6))`, `align-self: stretch` with its cells centred, `z-index: 1` over the cells that pass
  under it, and an opaque background: the page's `--bg` under the row's own tint. The row's hover,
  open and drag tints become one registered custom property (`--row-bg`, `@property`, so it fades
  as the row's background does today) that the row and its wrapper both paint. The head's wrapper
  paints `--bg` too: the head's own background is 86 % opaque, and the pinned corner is solid.
- **Indent survives the pin** (R6). A subtask row's indent is its left padding. The wrapper
  reaches back over that padding (`margin-left: calc(2px - var(--row-pad))`, `padding-left:
  calc(var(--row-pad) - 2px)`, which cancel for a subgrid's items), so it pins its whole left
  part, indent included, and a pinned subtask stays one step in from its parent. `--row-pad` is
  the line's left padding: `--s2`, and `--s2` plus `--indent` under `.task-kids`, the rule that
  sets that padding today.
- **The selection ring and the hairline stay visible.** The wrapper stops 2 px short of the row's
  top, bottom and left edge (the sticky offset's `-2px` hides that strip off the view's edge
  once pinned), so the keyboard's selection ring (`.is-selected`, an inset shadow on the row)
  and the row's bottom hairline are drawn round it, as today.
- **Full-width lines** (R6). A section's head, a lane's head and the add rows (a section's, a
  lane's, "Add subtask…", "Add section") are `position: sticky` at `left: calc(-4px - var(--s6))`
  (so they move the same 28 px as the rows' wrappers before they pin) and no wider than the view
  (`max-width: calc(100cqi + 2 * var(--s2))`), so their names, chevrons and inputs stay in view;
  while the list fits the view they are exactly as wide as today. While the pane is open from
  1100 px the view scrolls on past the list by the pane's width (`.list::after`), so there their
  `max-width` also gives up `--pane-now`, or the far right would carry them off the left. `100cqi` needs the
  view to be a size container, which a project's list already makes it from 1100 px; that rule
  starts at 720 px instead, where no fixed element lives in the view (the phone's quick-add
  button is below 720 px only, the reason the rule was limited).
- **The phone** (R5). Below 720 px the wrapper is `display: contents`, so the phone's row grid
  places the same cells as today. Its four placements that name a row's child (`.task-row >
  :first-child`, `> .tick`, `> .task-row__lead`, `> .task-row__chev`, in six rules) name the
  wrapper's child instead. The title floor applies only from 720 px. Nothing sticks there, and nothing is wider than the view.
- **Unchanged:** the head stays sticky at the top (`.view` is still the one scroller, both ways);
  the pane's spacer and scroll padding at 1100 px; drags (Sortable's handle is the grip, now inside
  the wrapper); `j`/`k`, which walk `.task-row`s.

### Design fit

- **Seam:** the list's grid (`--cols`, `--field-cols`) and the one place that fills it,
  `projects/list.html`; widths come from `cairn.db.fields`, beside the columns they size.
- **Adds:** one concept: a list line's task-column part (`.list__task`) is pinned at the view's
  left edge, and every full-width line sticks there too. Plus one function, `fields.widths`.
- **Cost:** about +45 / −15 production lines (fields.py +25 / −12, projects.py +1, list.html
  ±4, task_row.html +2, field_value.html ±1, cairn.css +25 / −8); tests, goldens and spec apart.
- **Case analyses:** none grown. Widths are one formula over a per-type chrome table, not a
  branch per type; the wrapper is one rule for every line, rows of any depth, head, My Tasks.
- **Deleted:** `.list--fields` and its three rules (the list's cap and the fields-only floor),
  `Field.width` and the four picked types' fixed widths.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `.list__task` sticky subgrid in rows and head; head sticky top as today; smoke step 18 |
| R2 | `fields.widths` (floor, labels, cap); pills' `title`; the pick button's name; smoke step 18 |
| R3 | `WIDTHS` for date, datetime, number, text unchanged; unit test |
| R4 | `.list` without `max-width`; one title floor for every project list |
| R5 | wrapper `display: contents` below 720 px; phone placements re-pointed; steps 10, 14–16 |
| R6 | wrapper's reach-back over `--row-pad`; sticky heads and add rows; smoke step 18 |
| R7 | `tests/browser/columns.py`, smoke step 18 on port 8798 |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before design (from the GOAL) and again against this draft. Touched: § 8 (the interface),
§ 9 (tests), § 2's rendering clause (templates read settled rights), § Conventions. No
high-blast-radius path is touched (`fields.py`, templates and the stylesheet aren't on the list),
so trigger 2 doesn't fire.

- **§ 8, every URL loads by itself** — no new route; the list page and its fragments render as
  today. Rows drawn alone (out-of-band answers) carry the wrapper too and inherit `--cols` from
  the page's `.list`, as they do now.
- **§ 8, built for every width (B18)** — the phone layout is untouched (R5); the medium and wide
  layouts both pin. Nothing is reachable only by hover: a cut label's full text is also the pick
  button's accessible name and is in the pane.
- **§ 8, service worker / vendored assets** — `cairn.css` is in `assets.SHELL`, and
  `assets.VERSION` digests everything under `static/`, so the changed stylesheet is a new version
  by itself. Nothing is loaded from a CDN.
- **§ 2, rights before render** — `fields.widths` reads labels, not rights; the templates' rights
  questions are unchanged and still answered by the settled set.
- **§ 9, tests** — the smoke step binds 127.0.0.1:8798 and uses a fresh data directory with
  invented people at `example.org`; goldens are rewritten on purpose, in a commit of their own.
- **§ Conventions** — `docs/architecture.md`'s "Phone and installable" paragraph says the list
  fills the view and pins its task column; `AGENTS.md` § Commands names step 18, its module and
  its port; no spec ids in `src/` or `tests/`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| A multi select's cell holding two or more labels shares its width among them | A row shows up to two pills and a "+N"; sizing for two longest labels would put most multi columns at the cap | Reading R2 as "the column fits its longest label whole", which a cell holding that label alone shows; a cell with more values cuts as the pills share (the full list is the button's name and each pill's title). Flagged to the foreman as a reading |
| Widths are estimated from a label's length, not measured | The seed asks for server-set widths with no measuring in the browser; a measured width would need a script and a second layout | Measuring in the browser: more code and a layout shift on load. The estimate errs wide; a label it underestimates still shows in full on hover and in its accessible name |
| My Tasks and a team's page lose the 1080 px cap too | One `.list` rule instead of a project-only one | Keeping the cap on them: a special case for lists the GOAL leaves free |

## 4. Rabbit holes (resolved)

- **Where a sticky box pins in a padded scroller.** A probe (Chromium, a 600 px scroller with
  24 / 32 px padding like `.view`) showed sticky insets count from the scroller's content box,
  as `.list__head`'s `top: calc(-1 * var(--s5))` already assumes: `left: calc(-1 * var(--s6))`
  pins at the view's edge. A row's wrapper moves with the row for the first 24 px of scroll, then
  stays.
- **A subgrid that reaches back over its row's padding.** In the same probe a subgrid wrapper with
  `margin-left: -p; padding-left: p` kept its cells exactly where they were (the subgrid's margin
  and padding cancel for its edge items), and Chromium pinned its border box at the inset, the
  negative margin ignored: a row indented 40 px kept its grip 40 px in while pinned.
- **How long a label is.** Twelve-pixel pill labels at weight 560 measured 5.2–7.8 px a
  character on the development machine's system font (short, capitalised words highest), so
  7.5 px with the floor covers realistic labels; CI's Linux fonts are of the same family of
  widths. A label the estimate cuts still has its full text on hover and in its name.
- **The view as a size container from 720 px.** It contains layout, so a fixed element in the view
  would be held by it; the only one is the phone's quick-add button, below 720 px. The 640 px
  container query (narrower assignee and due) can't newly match at 720 px or more, where the view
  is at least 656 px wide.
- **Adversarial review** (one pass, appetite small): see § 4.1.

### 4.1 Adversarial review

One fresh reviewer read GOAL, PLAN and TECH against the code (1 HIGH, 7 MEDIUM, 3 LOW). Folded:

- **HIGH, a hollow phone check.** `no_sideways` measures the document, which never scrolls
  (`.view` does), and deleting `.list--fields` would drop its phone `min-width: 0`. The floor is
  now scoped to 720 px and up, and step 18's `phone` check measures `.view` and the list.
- **`pinned` would fail when right** (everything shifts 28 px as it pins): it compares positions
  at two scrolled offsets and asserts the grip is inside the view.
- **"Over the cells" untested:** `elementFromPoint` at the view's left edge and at the wrapper's
  right edge, on a scrolled row, must land in `.list__task`, and its background must be opaque.
- **A multi select's two pills** share the width: kept, as a deviation row and a flagged reading.
- **The open pane** lets the view scroll past the list: the full-width lines give up the pane's
  width; `heads-in-view` runs once with the pane open.
- **`[task-end]` in all five `--cols`:** a unit test over the stylesheet; `pinned` and
  `heads-in-view` also run at 820 px, where My Tasks' and the narrow container's grids apply.
- **The phone wording:** on `main` a phone row hides only empty cells and shows filled ones as
  pills; the GOAL gets a dated clarification and the check follows `main`. Six phone rules, not
  four.
- **Capital-heavy labels** ran 5–10 px short at 7.5 px a character: two rates (8.5 / 7.2) and 4 px
  of slack; step 18 seeds an all-capitals label and checks every visible pill and name.
- **Drag autoscroll near the edge:** `drag-scrolled` asserts `scrollLeft` is unchanged by the drop.
- **LOW:** the floor is 104 px (today's narrowest column), not 88; the wrapper's `align-self`,
  the drag states' `--row-bg`, a registered `--row-bg` for the fade, and a 4 px deeper inset for
  the full-width lines are spelled out above; TECH's presence check greps the step's call site.
- Not taken: painting the head's translucent, blurred background in its pinned corner (a special
  case for a difference only the 14 % show-through reveals).

## 5. Risks & open questions

- **Focus under the pinned column.** Shift-tabbing back to a cell the pinned column covers moves
  focus under it, since the browser counts that cell as in view. It stays reachable (the pane has
  every value, and scrolling shows it); a `scroll-padding-left` as wide as the pinned column would
  fix it, but that width isn't a CSS value today. Not planned; the next cycle gives the task column
  a width, which makes it one line. Recorded in `issues/list-wide-columns-focus-under-pin.md` with
  a `ROADMAP.md` entry by P2.
- **Label width on another font.** The estimate is in px for the system font stack; a much wider
  fallback font could cut more labels. The floor and the 7.5 px figure leave room; the smoke's
  check runs on CI's Linux fonts too.
- **Sortable's drag image.** The dragged clone keeps the wrapper's opaque background over
  Sortable's own tint; at the ghost's 35 % opacity the difference is a few percent. Checked by eye
  in the screenshots.

## 6. Verification strategy

- **P1** — `tests/test_fields.py` (or a new `tests/test_list_widths.py`): `fields.widths` on a
  seeded project gives 104 / 140 / 92 / 152 for date, datetime, number and text; a select's width
  grows with its longest label, archived included, holds the floor with short labels and the cap
  with a long one; a team column follows the longest team name and a person column the longest
  first name; the list page's `--field-cols` carries those numbers; the pick button's name holds
  the full labels. Red on base: `fields.widths` doesn't exist.
- **P2** — smoke step 18 (`tests/browser/columns.py`, 127.0.0.1:8798): a project with eight field
  columns of every type and realistic labels (one select label longer than the cap), sections,
  a grouped copy and an open parent with subtasks, at 1280 × 900 and 375 × 812. Checks:
  `overflows` (the view scrolls sideways), `labels-fit` (every visible pill and name in a label
  column whole, an all-capitals one included, except the over-cap status, whose `title` and button
  name hold it in full), `pinned` (at two scrolled offsets every row's checkbox and title, the
  head's "Task name" and a subtask's indent are in the same place, inside the view; nothing covers
  a title; `elementFromPoint` at the view's left edge and at the wrapper's right edge lands in the
  opaque `.list__task`), `heads-in-view` (section names and add rows inside the view while
  scrolled, and again with the pane open), `drag-scrolled` (a row dragged by its grip while
  scrolled lands, is kept on reload, and the view didn't scroll back), `lanes-in-view`,
  `medium` (`pinned` and `heads-in-view` at 820 px), `fills` (a project without fields is as wide
  as its view at 1440), `phone` (`.view` doesn't scroll sideways, the list is no wider than the
  view, head hidden, a filled cell as a pill under its title), no page errors. `--shots`: `columns-desk-light`, `columns-desk-dark` (scrolled), `columns-phone-light`.
  Red on base: no `.list__task`, nothing pins.
- The full profile verify on every phase: `ruff check`, `ruff format --check`, `pytest` (goldens
  included), the smoke under the shared lock.
- **No gate sees:** how the pinned edge reads while scrolling (does the edge need a shadow?), the
  widths' look on a real imported project, the drag image. They are the human checklist in P2,
  with the screenshots.

---

*Backing research: none (lean path); the probes are summarised in § 4.*
