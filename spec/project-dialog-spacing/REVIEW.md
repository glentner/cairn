# REVIEW — The project dialog's labels sit clear of their controls

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 1428c3a  ·  **Base:** main (9f100dc)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`: the orchestrator's runs in
`orch/`, the reviewer's probes, logs and screenshots beside them (`base/` and `head/`).

- `uv run ruff check . && uv run ruff format --check .` → all checks passed, 257 files formatted.
- `uv run pytest` → 832 passed, none failed or skipped (`orch/pytest.log`).
- `uv run python -I spec/project-dialog-spacing/verify/dialog_layout.py --shots …` (the
  spec-held gate) → `all ok`, 21 checks: label above the pill (legend bottom 4 px above the pill
  top, fieldset paints no background) and Colour's gap equal to the visibility label's (12.0 px
  each) in both dialogs, both themes, desktop and phone; the Settings theme switch
  pixel-identical against the base's CSS and its template unchanged (`orch/gate.log`).
- `uv run python -I .local/review1/probe_dialogs.py` on HEAD and on base (a detached base
  checkout, since removed) → per-fieldset margins and gaps in every dialog with a fieldset, with
  screenshots (`{base,head}/measure.json`, `{base,head}/*.png`).
- `uv run python -I .local/review1/probe_switch.py {head,base}` → the visibility pill's size, the
  choices' sizes, the radio group's accessible name, and a save of the settings dialog
  (`switch-{base,head}.log`).
- The full browser smoke was not run here; CI runs it.

## Requirement → evidence matrix

All rows verified by the blind reviewer, by executed probe; the gate re-checks R1–R3.

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `projects/form.html` (the switch moves into a `div.segmented` under the legend); `cairn.css` (`.segmented legend` rule dropped) | `probe_dialogs.py`: legend-to-pill went from −17.4 px (legend inside the pill) on base to +4 px on HEAD, in both dialogs, themes and widths; gate `label` checks | ✅ |
| R2 | `cairn.css` (`.dialog fieldset` keeps its block margin, so `.stack` reaches the swatches) | `probe_dialogs.py`: gap above Colour 0 px on base, 12 px on HEAD, equal to the gap above "Who can see it"; gate `colour` checks | ✅ |
| R3 | No change to `account/theme_form.html` or `.theme-switch` | Theme-switch screenshots byte-identical base vs HEAD in all four cases (`theme-*.png`); gate `theme` checks | ✅ |
| Non-goal: other forms and dialogs | — | Add-field dialog screenshots byte-identical base vs HEAD (default kind and Number); the team form never renders in a dialog and measures the same | ✅ |
| Non-goal: restyling the switch | — | Choices' sizes and the 44 px phone targets unchanged; **the pill's size changed** | ❌ F1 |
| Non-goal: controls and announcement | — | `get_by_role("group", name="Who can see it")` finds 2 radios on both trees; saving stores the visibility on both | ✅ |

Unmapped changes (possible scope creep): none. The seed's `status:` moves to
`adopted:project-dialog-spacing`, which is accurate. No spec ids in the touched source (grep empty).

## Findings

### F1 [LOW/CONFIRMED] The visibility pill grew by its 3 px padding
- **Where:** `src/cairn/web/templates/projects/form.html:38` (the new `div.segmented`), with
  `src/cairn/web/static/css/cairn.css:1154` (`.segmented { padding: 3px }`).
- **Reach:** every new-project and project-settings dialog, for anyone who may change visibility.
- **Failure scenario:** on base the pill was the fieldset, and `.dialog fieldset { padding: 0 }`
  (0,1,1) outranked `.segmented { padding: 3px }` (0,1,0), so the selected choice sat flush with
  the pill's edge. The pill is now a `div` that rule doesn't match, so it takes the component's
  3 px padding: at desktop the pill goes from 223.8 px wide to 229.8 px, and the selected choice
  now sits inside a visible 3 px ring. The GOAL's non-goal says the pill and its sizes stay as
  they are.
- **Evidence:** `switch-base.log` vs `switch-head.log` (pill width 223.84 → 229.84 px; choices
  100.4/121.5 × 28.8 px desktop and × 44.0 px phone on both); compare
  `base/new-project-dark-desktop.png` with `head/new-project-dark-desktop.png`.
- **Touches:** the GOAL's non-goal *Restyling the switch*. No R-ID; no § Invariants section.
- **Context for the ruling:** HEAD's pill now matches the Settings theme switch, the other use
  of `.segmented` (34.84 px tall at desktop with the same padding), and base's zero padding came
  from a cascade accident, not from a rule about dialogs. Two ways to close it:
  1. restore the old look with a dialog-only special case (`.dialog .segmented { padding: 0 }`),
     which the reviewer doesn't recommend; or
  2. a ruling on the non-goal that the pill follows the `.segmented` component's own padding,
     as in Settings, which closes F1 with no code change.

## Seeded coverage observations

- **The team form's Colour label touches the boxes above it.** In Admin → Teams the "Colour"
  legend sits 0 px under the Name/Description row on base and on HEAD: `.team-form fieldset
  { margin: 0 }` outranks `.stack`, the mechanism this cycle fixed in the dialog. It is outside
  any dialog, so this diff doesn't touch it, and the GOAL's non-goals send it to a seed
  (`{base,head}/measure.json`, the `teams/*` entries). Filed by the build round that remediates.

## Other fieldsets in dialogs, before and after

`.dialog fieldset` now keeps its block margins. The UA stylesheet sets only inline margins on a
fieldset, so the vertical gap comes from author rules alone.

- **Add-field dialog (`fields/add.html`, "Kind"):** no change. Screenshots byte-identical in light
  and dark, desktop and phone, with the default kind and with Number checked. `.field + .field`
  already outranked `.dialog fieldset` on base: margin-block 12/0 px on both trees, legend 4 px
  above the choices.
- **Team colours (`admin/team_colours.html`):** never renders in a dialog (only `/admin/teams`),
  so unaffected; see the observation above.
- **Theme form (`account/theme_form.html`):** only on the Settings page; see R3.
- **The project form's own fieldsets:** swatches margin-block 0 → 12 px above (R2), 12 px below
  on both; visibility 12/0 px on both, label-to-control 8 → 4 px, the same as every other label in
  the form. No overlap, doubled gap or label on a control anywhere.

## The dark-theme human check (TECH's open item)

The orchestrator looked at the four dark-theme pictures from the build's gate run (new project and
project settings, desktop and phone). Each label sits above its control with the form's gap;
"Who can see it" is clear of the pill; the gap above "Colour" matches the others. The legends
("Colour", "Who can see it") sit about 2 px right of the "Emoji" and "Name" labels, the browser's
own legend padding, which is the same on base. The pill's padding ring in these pictures is F1.

## Human-gate triggers

None. F1 cites `projects/form.html` and `cairn.css`, neither on the high-blast-radius list, and
violates no `[human gate]` section (`AGENTS.md` § Invariants).

## Cycle 2 — foreman ruling and spot fix

- **Reviewed commit:** cb4f967  ·  **Date:** 2026-12-02  ·  **Verdict:** approved, by the
  foreman's ruling on cycle 1's only finding (LOW) and a spot-checked fix, under the LOW-only
  spot-fix path; no fresh blind review.

**Ruled.**

- **F1 → ruling (b).** The visibility pill follows the `.segmented` component's own padding, as
  the Settings theme switch does; `main`'s zero padding was a cascade accident. GOAL's non-goal
  *Restyling the switch* is reworded so it no longer promises the pill's old size. No code
  change; F1 is closed.
- **The seeded observation (team form) → fixed in this cycle.** GOAL gains R4: in Admin → Teams
  the gap above "Colour" equals the gap between Name and Description. `.team-form fieldset` now
  resets `margin-inline` only, as `.dialog fieldset` does since cycle 1. No seed is filed for it.

**Checked.**

- Class sweep: the two fieldset margin resets in `cairn.css` (`.dialog`, `.team-form`) are the
  only ones; no other stylesheet has a fieldset rule.
- Team form, measured before and after in both themes at desktop and phone: gap above Colour
  0.0 → 12.0 px, gap between Name and Description 12.0 px throughout (horizontal at desktop,
  vertical once the row wraps on a phone); the gap below Colour and the swatches' inline margin
  unchanged. A team card's edit form measures 12.0 px above Colour too. Screenshots looked at
  (dark desktop before and after, light phone after).
- The spec gate gained a `team` check; on the pre-fix stylesheet it went red in all four cases
  (`above Colour 0.0px, fields 12.0px`) with every other check ok.
- Gate on cb4f967's tree: `ruff check` and `ruff format --check` clean; `uv run pytest` 832
  passed (4,928 with subtests), none failed or skipped; `dialog_layout.py` all ok, 25 checks;
  the browser smoke, under the shared lock, all 16 steps passed.
