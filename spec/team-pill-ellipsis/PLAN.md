# PLAN — A pill too long for its place ends in an ellipsis

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The lean path: no research fan-out
> (`kind: fix`, `appetite: small`); the prototype is [`research/prototype.patch`](research/prototype.patch).

## 1. Summary

Make `.pill` a block (`inline-block`, `vertical-align: top`), so every pill everywhere ends a
too-long label in an ellipsis, and delete the per-place rules that did that for a few pills. Two
containers that let a long name widen them are bounded: the pane's values wrap inside their
colour (one rule on the pane's field list), and Admin → Teams keeps its cards to the view. The
editors list's team pill, which holds a remove button, gets a name span that ends in an
ellipsis. The owning-team select gets `text-overflow: ellipsis`, and the pills that lacked a
`title` get one. A new smoke step measures it in Chromium at 1440 and 375 px.

## 2. Design

All production changes are in `src/cairn/web/static/css/cairn.css` and four templates.

**The shared rule.** `.pill` changes from `inline-flex` (with `align-items` and `gap`) to
`display: inline-block; vertical-align: top`. Its `overflow: hidden; text-overflow:
ellipsis; white-space: nowrap; max-width: 100%` already ask for an ellipsis, and a block honours
them. Inside a flex or grid row a pill is a flex item (blockified, so `vertical-align` is moot
there); it is a scroll container, so its automatic minimum width is 0 and it shrinks to its
room. `vertical-align` matters only where a pill sits in a line of text. A block that clips
sits on its bottom edge there; `top` puts it back where `inline-flex` put it, because in every
line Cairn draws a pill beside text the pill is the line's tallest box (see §4 for the measured
choice). The `--short` comparison (§6) on the prototype: 594 fitting pills in both, 0 moved.

**Redundant special cases deleted** (each re-asserted what the shared rule now does):
`.lane__value .pill`'s `display`, `max-width`, `overflow` and `text-overflow` (its font size and
padding stay); `.fcell .pill { display: inline-block }` and its comment; `display:
inline-block` in the two narrow-view `.task-row__team` rules (their `max-width: 72px` stays);
`.project__readonly`'s `inline-flex` and `gap` (the View only pill is a plain pill now).

**The lock.** A pill's lock icon lost the flex `gap`, so `.pill .lock` gets `margin-right:
var(--s1)` (the same 4 px) and `vertical-align: -1px`.

**The pane shows a value whole (Q2).** One rule beside `.fields dd`: `.fields
.pill:not(.picker .pill) { white-space: normal; overflow-wrap: anywhere; }`. A value's picker
opens as a popover inside the pane's field list, and its choices still end in an ellipsis (R2):
the step caught them wrapping to three lines without the `:not`. `.fields` is the pane's field lists only
(`task_detail.html`, `task_fields.html`, `task_people.html`); a value pill there wraps inside its
colour, the way the pane already wraps a multi-select's pills, so its min-content is a word, the
pane's grid (`88px minmax(0, 1fr)`) bounds it, and the pane stops scrolling sideways. That covers
the custom fields and the view-only owning team (`team_field.html`'s pill in a `dd`). That last
pill stays a flex box: `.fields dd > span:not(.fval):not(.pill-select)` (`display: inline-flex;
min-height: 32px`) outranks `.pill`, and its text wraps as the flex box's anonymous item. That
rule, which also makes `.fields dd > .pill`'s `min-height` and `padding` dead, is pre-existing and
left alone: changing it would move a pill that fits (R8).

**The owning team's select (R4).** `.fields select.pill-select` adds `text-overflow: ellipsis`,
which Chromium and WebKit draw on a select (checked during shaping), and `team_field.html` gives
the select `title="{{ detail.team_name }}"` while it holds a team (R7).

**The editors list (R5).** `projects/editors.html` wraps the team's name in `<span
class="editors__name">`, and `.editors__name { overflow: hidden; text-overflow: ellipsis; }` sits
beside `.editors__team` (a scroll container's automatic minimum width is already 0), which stays a flex box so its button keeps its place.
The span is needed because an ellipsis ends a block's last line: with the button inline in a
block pill, the ellipsis would hide the button, not the name.

**Admin → Teams (R6).** `.team-list` is a grid whose one implicit column was as wide as the
longest card's min-content, so a long name widened every card past a phone's screen and hid each
card's Edit button. It gets `grid-template-columns: minmax(0, 1fr)`; `.team-card__name` gets
`min-width: 0; flex-wrap: wrap; overflow-wrap: anywhere` so the pill takes the row's width and
ends in an ellipsis, and the handle (up to 48 characters, one word) wraps below it.

**Titles (R7).** The picker's three pill spans, the team card's pill and the owning-team select
get a `title` with the name. Every other pill that can end in an ellipsis already has one (a value's, a lane head's, the
row's owning team's, the editors list's).

**The smoke step.** `tests/browser/pills.py`, step 23 on port 8806 (8803, 8804 and 8805 are
claimed by the touch, board and graph cycles in flight), seeds the long names and visits a project's list, My
Tasks, a grouped list, the pane as editor and as viewer, the picker, Admin → Teams and the
project's settings, at 1440 px with a mouse and 375 px with touch (the picker opens as a sheet
there). It reads every pill's drawn box and the place that holds it, and fails on a pill cut
mid-letter or with lines cut off, one past the pane, a dialog or the window, an ellipsis with no
title, an ellipsis in the pane, a hidden button, or a page, pane or view that scrolls sideways
(only a wide list's view may, at 720 px and up). It asserts the long names do what the R-IDs say
in each place, filtered to that place (an ellipsis; or whole, counted in text lines from a
Range's rects), so it can't pass by finding nothing or by finding a pill elsewhere on the page. It taps the editor team's remove button last.
`tests/browser/smoke.py` imports it and runs it as step 23 (an import, a port constant, a
method, a list entry and its docstring line); `AGENTS.md` lists its command and the port range.

### Design fit

- **Seam:** the stylesheet's shared `.pill` rule, which every pill already takes.
- **Adds:** nothing a reader must hold beyond "a pill is a block"; the pane's values wrap.
- **Cost:** +22 / −21 production lines in the prototype (CSS +16 / −15, templates +6 / −6),
  tests and spec apart.
- **Case analyses:** none grown. The editors list's name span is the one pill whose content is
  more than text; a block pill can't end its name before an inline button, so this is
  structural, not an override (deviation row below).
- **Deleted:** the lane head's ellipsis rule, `.fcell .pill`, the two narrow-row `inline-block`s,
  `.project__readonly`'s flex box.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `.pill` a block; the narrow-row rules keep only their `max-width` |
| R2 | the same rule, now the only one (lane head, cell and picker overrides deleted) |
| R3 | `.fields .pill` wraps; the pane's grid bounds it |
| R4 | `text-overflow: ellipsis` on `.fields select.pill-select` |
| R5 | `.editors__name` span and rule; `.editors__team` stays a flex box |
| R6 | `.team-list` one bounded column; `.team-card__name` shrinks and wraps |
| R7 | `title` on the picker's and the team card's pills and on the owning-team select |
| R8 | `vertical-align: top`, the lock's margin; `verify/r8.sh` compares with the base |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before and after the design: § 8 (the interface) and § 9 (tests), and § Conventions.

- § 8, built for every width (B18): the change is width-independent CSS; measured at 1440, 1024
  and 375 px. Nothing becomes reachable only by hover: a cut name's full text is the pane by
  touch, and the picker and Admin → Teams still list every name (R7's titles are for the mouse).
- § 8, the service worker precaches `assets.shell(…)` by `assets.VERSION`, a digest of
  `static/`, so the stylesheet change moves the version by itself (coupled core: `static/` with
  `assets.py`; nothing in `assets.py` changes).
- § 8, every URL loads by itself / a change answers with the page: no route changes.
- § 9, goldens: `tests/golden/rows/` holds list and pane HTML; no template they cover changes
  (picker, editors list and team card aren't in them), and the prototype's `tests/test_row_html.py`
  passes unchanged. If a golden moves anyway, it is rewritten in its own commit.
- § 9, the smoke binds 127.0.0.1 only and uses made-up people (step 10's).
- § Conventions: no user-facing text changes; `AGENTS.md`'s command list and port range change
  with the step. `docs/architecture.md`'s map lists source modules, not smoke steps; unchanged.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The editors list's team pill keeps its own flex box and gains a name span | it holds a button; a block pill's ellipsis would hide the button, not the name (R5) | the shared rule alone: proven to hide the button on `main` (the shaping probe's `BUTTON-HIDDEN`) |
| A new smoke step and port | layout is only measurable in a browser; pytest renders no CSS | extending step 18 (`columns.py`): its column-width checks are sized by the longest team, and an 80-character team would change what they measure |

## 4. Rabbit holes (resolved)

- **Baseline of an `inline-block` with `overflow: hidden`** is its bottom margin edge, so a pill
  in a line of text would rise. `middle` moved Admin → People's "Member" pill 0.6 px at 375 px
  (the `--short` comparison, after the review widened it). Measured against `inline-flex` on
  Admin → People, a team's page, the private Inbox, the pane and a list, at 1440 and 375 px:
  `middle` 0.62 px worst, `baseline` with `baseline-source: first` 5.3 px, `text-bottom` 2.3 px,
  `top` and `bottom` 0 (`.local/team-pill-ellipsis/valign.py` in the prototype). `top` it is.
- **`overflow: clip`** would keep the text baseline, but a clip box is not a scroll container,
  so a flex item's automatic minimum width becomes its whole text and nothing shrinks. Rejected.
- **The pane cut** was not the `.pill` rule: a value's box was as wide as its text because the
  pill's min-content was its whole line. Wrapping makes its min-content a word; the shaping probe
  on `1261aa4^` showed it predates `list-wide-columns`.
- **A select's ellipsis**: `text-overflow` on a `<select>` draws "…" in Chromium and WebKit
  (shaping's `select_ellipsis.py`).
- **The team card's handle** is cut at 48 characters by `teams.slugify`, one word; it wraps
  below the pill rather than ellipsizing (it isn't a pill, and wrapping needs no title).
- **Adversarial review** (one fresh reviewer, one pass, 2026-12-03) found the gates, not the
  CSS, weak. Folded in:
  - HIGH: R3 for a viewer was unguarded (an ellipsis passed in the pane, and a 32 px one-line
    pill passed a height check). Both READs now flag an ellipsis inside `.fields`, the step
    asserts the long team and status are whole for Ada and for Bo, and lines are counted from a
    Range's rects, not the box's height.
  - R8's comparison keyed pills by place and text, so two alike pills overwrote each other, and
    it ignored `x`. It now numbers alike pills and compares x, y, width and height.
  - The "a list scrolls sideways" exclusion now holds only at 720 px and up; at 375 the view
    must not scroll sideways.
  - The lane-head and picker assertions could pass on a list cell's pill: READ now returns the
    place holding each pill, and the assertions filter on it.
  - The picker is measured at 375 too (tapped open as a sheet).
  - The owning-team select gets a title (R7), and its title is checked like a pill's.
  - R8 sampled no pill in a line of text, where `vertical-align` acts: the `--short` run now also
    visits Admin → People, a team's page and the private Inbox (the lock and "Private"), and
    draws a "via API" pill in the pane's history and a "+1" pill in a row.
  - LOW: an ellipsis now needs `overflow` other than visible; a wrapped pill with lines cut off
    is a defect; Admin → Teams must end the name in an ellipsis at 375; `.editors__name`'s
    `min-width: 0` was redundant and is dropped.
  - Not folded: the select is measured with a canvas (a 40 px allowance for its arrow and
    padding); its screenshots back it. The board's cards aren't on `main`; the probe can visit
    them once board-view lands.
- **Dry-run mutation** (code-plan Step 5): with `.pill .lock`'s margin removed, the comparison
  printed the moved View only pills but `r8.sh` exited 0, because a `| tee` took its exit
  status. The script now keeps the comparison's status.

## 5. Risks & open questions

- **Merge with the board and touch cycles.** `cairn.css` (board adds its own section; this cycle
  edits other lines), and `tests/browser/smoke.py` (both siblings add steps; this one adds step 23
  on port 8806). The smoke's step number and port reconcile at landing; the edit is small.
- **A wrapped pill's shape.** A two- or three-line value pill in the pane keeps the pill radius,
  so it reads as a capsule; the text clears the curve by its padding. A human looks at the
  screenshots (§6).
- **A team's chip on a person's page** (`people/person.html`, a `.chip` that is a flex box with
  `text-overflow`) cuts a long team name the same way, with no title. It isn't a pill, so it is
  outside this contract; this cycle seeds it as `issues/person-team-chip-ellipsis.md` with a
  `ROADMAP.md` entry.

## 6. Verification strategy

- **Red first:** `tests/browser/pills.py` run on the base fails on the row's owning-team pill
  ("cut mid-letter"), before any fix (dry run, 2026-12-03).
- **The gate:** the profile's verify (ruff, pytest, the smoke with step 23), then
  `verify/pill_probe.py` (every place, three widths, both themes, zero defects) and
  `verify/r8.sh` (the `--short` comparison with the base, zero moved).
- **Durable:** step 23 stays in the smoke; the probe and `r8.sh` are this cycle's record.
- **For a human:** the before and after screenshots of the pane, the row, the editors list and
  the team card at 375 and 1440 px (`.local/team-pill-ellipsis/`): a wrapped pill's look, and
  that a pill beside text sits level with it. Safari is the touch cycle's; the step runs Chromium.

---

*Backing research: [`research/prototype.patch`](research/prototype.patch).*
