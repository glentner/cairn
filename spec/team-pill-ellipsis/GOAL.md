# GOAL — A pill too long for its place ends in an ellipsis

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** team-pill-ellipsis
- **kind:** fix
- **appetite:** small

## Problem

A team's name may be 80 characters, and a select option's label 60. Cairn draws each as a
coloured pill, and in several places a long one is cut off at the edge of its room, mid-letter,
with nothing to show that it goes on. Some of those places lose more than the end of the name: a
control beside it, or the page's width.

Measured on `main` (`e6659bc`) with an 80-character team, a 60-character status and a long tag, at
1440, 1024 and 375 px wide, light and dark (the probe under Related materials; light and dark
measure the same):

| Where | 1440 | 1024 | 375 |
|---|---|---|---|
| A list cell's value (team, select, tag) | ellipsis | ellipsis | ellipsis |
| A lane head (grouped by owning team) | ellipsis | ellipsis | ellipsis |
| A value picker's choices | ellipsis | ellipsis | (a sheet) |
| **The row's owning-team pill**, in a project's list and in a grouped list | cut | cut | cut |
| **The row's owning-team pill**, in My Tasks | cut | cut | ellipsis |
| **A custom field's value in the pane** (team, select), editor or view-only | runs past the pane's edge | same | same |
| **The owning team in the pane**, view-only | cut | cut | cut |
| **The owning team in the pane**, for an editor (a select) | cut | cut | cut |
| **Project settings → Editors**, a team listed as an editor | cut, and its remove button is hidden | same | same |
| **Admin → Teams**, a team's card | fits | fits | cut, and the card runs off the screen |

Two different things go wrong. Where a pill is "cut", its box is the right size but its text stops
mid-letter at the box's edge: the seed traces that to the shared `.pill` rule
(`src/cairn/web/static/css/cairn.css:338`), a flex box, which `text-overflow` passes by; the
places that do end in an ellipsis make the pill a block first (`:779`, `:1459`, and the narrow
grids at `:1773` and `:2030`). Where a value "runs past the pane's edge", the pill does end in an
ellipsis, but its box is as wide as its whole text, so the pane cuts it and scrolls sideways. That
second one is not the `.pill` rule, and it was present before `list-wide-columns` made a value's
pill a block: the same probe on `1261aa4^` shows it. The seed's 2026-12-02 note that the pane now
ends in an ellipsis is wrong for the pane. Both mechanisms are the seed's and this probe's reading
and stay unverified until the plan step.

The defect is **pre-existing**: the shared `.pill` rule came in with the first commit
(`f330fae`), and every place it still cuts came before the repo adopted the factory (`5d4505f`):
the owning-team pill and the team card with `7295875`, the pane's custom fields with `7b71a68`,
the editors list with `2df2c08`. Found by `section-groups`' review
(`spec/section-groups/REVIEW.md:115`).

## Outcome / vision

A name too long for its place ends in "…" inside its colour, wherever it is drawn, so a reader
sees at once that it goes on, and its full text is never further than a hover with a mouse or a
tap into the task by touch. A pill that fits looks exactly as it does today. The board's cards,
which another cycle is building from the same pills, get the same behaviour without anything of
their own.

## Acceptance criteria (the contract)

Each is checked at 1440 by 900, 1024 by 800 and a 375 by 812 touch phone, in the light and dark
themes, with an 80-character team name and a 60-character option label (the probe's pages).

- **R1** — WHEN a task's owning team has a name longer than the room for it in a row (a project's
  list, a grouped list, My Tasks), the row's team pill SHALL end in an ellipsis inside its colour.
- **R2** — WHILE a list cell, a lane head or a value picker shows a value too long for its room,
  its pill SHALL end in an ellipsis inside its colour, as it does on `main`.
- **R3** — WHEN the task's pane shows a custom field's value or the owning team, and the value is
  longer than the pane has room for, the value SHALL show in full, wrapped onto more lines inside
  its colour, the value SHALL stay inside the pane, and the pane SHALL NOT scroll sideways.
- **R4** — WHEN an editor sees the pane's owning-team control holding a name too long for it, the
  control SHALL end the name in an ellipsis.
- **R5** — WHEN Project settings lists a team as an editor and its name is too long for the
  dialog, the name SHALL end in an ellipsis and the team's remove button SHALL stay in view and
  work.
- **R6** — WHEN Admin → Teams shows a team whose name is too long for its card, the team's pill
  SHALL end in an ellipsis, and the page SHALL NOT scroll sideways.
- **R7** — WHEN a pill ends in an ellipsis, pointing at it with a mouse SHALL show its full text.
- **R8** — A pill whose text fits its room SHALL keep its size and position (within half a
  pixel) on every page the probe visits, at each of its widths and in both themes, compared with
  `main` at `e6659bc`.

## Non-goals (no-gos)

- **Longer or shorter limits.** A team name stays up to 80 characters and an option label up to
  60; a column's width rules (`list-wide-columns`) stay as they are.
- **A new way to read a cut name.** No tap-to-reveal, tooltip widget or popover: the full text is
  the pill's `title` with a mouse, and the pane by touch (Q2).
- **Restyling pills.** Colours, sizes, padding and radii of a pill that fits stay as they are
  (R8). The short fixed pills (Public, Private, View only, Admin, via API) only have to keep
  their look.
- **Names that aren't pills.** A person's chip or avatar, a project's name, a section's name and a
  task's title are out of scope; a defect found there is seeded.
- **The board view's own files.** `board-view` is changing `components/task_row.html`,
  `projects/list.html` and a new board section of `cairn.css`; this cycle doesn't edit them beyond
  what R1 needs, and says so if it must.

## Clarifications

- **Q1 (seed R2) — which pills R1–R7 cover.** The seed asked whether the fix covers every pill
  holding a name, or the team field's alone. On `main` the team field already ends in an ellipsis
  in a list cell (`list-wide-columns`, 2026-12-02); what still cuts is in the table above. —
  **A:** every pill that holds a name a person typed (a team's name, an option's label), in every
  place the probe measures, with the editors list and the select gated by Q3 and Q4. The foreman's
  brief for this cycle sets that scope ("Check the option pills and the owning-team pill on
  screen too … a fix in the shared rule carries to [the board card]"). (resolved 2026-12-03)
- **Q2 — in the pane, does a long value end in an ellipsis, or show whole?** The pane is where the
  seed's Outcome sends a touch reader for the full name, but today a long value runs past the
  pane's edge either way.
  - **(a)** Show it whole: in the pane, a value too long for one line wraps inside its colour,
    so the pane is where anyone, by touch or mouse, reads the full name. Everywhere else ends
    in an ellipsis. **Recommended:** it is the only place a touch reader can see a team's or an
    option's full text (a phone has no hover, the picker cuts at 210 px), and the pane already
    wraps a multi-select's pills onto more lines.
  - **(b)** Ellipsis in the pane too, the same as everywhere. One behaviour, but on a phone the
    full name is then shown nowhere a member can reach (Admin → Teams is for admins).
  - **A:** (a), the foreman's ruling (resolved 2026-12-03): the pane shows a long value in full,
    wrapped inside its colour, and everywhere else ends in an ellipsis. The wrap is one rule for
    the pane's values, the way the pane already wraps a multi-select's pills, not an override per
    field, and it ends the pane's sideways scroll (R3).
- **Q3 — is the editors list (Project settings) in scope?** Its team pill holds a button, so the
  shared rule alone won't end it in an ellipsis; it needs its own change in
  `projects/editors.html`, which no other cycle is touching.
  - **(a)** In scope (R5). **Recommended:** a long team name hides the button that removes the
    team as an editor, which is a lost control, not only a cut word.
  - **(b)** Seed it; drop R5.
  - **A:** (a), the foreman's ruling (resolved 2026-12-03): in scope; a hidden remove button is a
    real defect.
- **Q4 — is the editor's owning-team control in the pane in scope?** It is a native select
  dressed as a pill, not a `.pill`.
  - **(a)** In scope (R4). **Recommended:** it is the most visible place a long team name sits,
    and a select's text ends in an ellipsis with one declaration in Chromium and WebKit (checked,
    `select_ellipsis.py`); opening it lists the names in full.
  - **(b)** Out of scope: leave the browser's own cut; drop R4.
  - **A:** (a), the foreman's ruling (resolved 2026-12-03): in scope.
- **Q5 — how the fix is built.** **A:** the foreman's ruling (resolved 2026-12-03): one rule in
  `.pill` that every pill gets, `inline-block` with an explicit `vertical-align` or another
  construction, whichever keeps R8's comparison clean in the fewest lines with no override per
  place. The per-place ellipsis rules the shared one makes redundant (the lane head's, the narrow
  row's owning-team pill's) are removed, so there is one way to end a pill, not three. The lock
  icon inside a pill gets its own spacing. The missing `title`s are added (R7). Before anything
  is reworded or moved, `tests/` is searched for it; goldens that move are rewritten in a commit
  of their own whose diff is only what the R-IDs name.

## Related materials

- Seed: [`issues/team-pill-ellipsis.md`](../../issues/team-pill-ellipsis.md)
- Found by: `spec/section-groups/REVIEW.md:115`; earlier contracts touching the same rules:
  `spec/team-field/`, `spec/list-wide-columns/` (its value pills' ellipsis is R2's to keep).
- Source: `src/cairn/web/static/css/cairn.css` (`.pill` `:338`, `.lane__value .pill` `:779`,
  `.task-row__team` `:850`, `.fields` `:1045`, `.fcell .pill` `:1459`, `.fields--custom
  .fval__pick` `:1489`, `.editors__team` `:1706`); `components/task_row.html:99`,
  `components/team_field.html:5`, `components/field_value.html`, `projects/editors.html:25`,
  `admin/team_card.html:27`, `fields/picker.html`.
- Probe (gitignored, in the worktree): `.local/team-pill-ellipsis/probe.py`, run as
  `uv run python .local/team-pill-ellipsis/probe.py --out .local/team-pill-ellipsis/before`
  (`--compare before/pills.json after/pills.json` for R8); its screenshots of `main` are in
  `.local/team-pill-ellipsis/before/`, and of `1261aa4^` in `parent-1261aa4/`.
