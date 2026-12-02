# GOAL — The project dialog's labels sit clear of their controls

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** project-dialog-spacing
- **kind:** fix
- **appetite:** small

## Problem

The dialog for a new project, and for a project's settings, has two labels that crowd their
neighbours:

- **"Who can see it" sits on its switch.** The grey pill behind the two choices ("Only me",
  "Everyone here") runs up behind the label, so the label reads as part of the switch rather than
  a heading above it. It shows most in the dark theme.
- **"Colour" sits against the emoji box.** The other fields in the dialog have a gap above their
  label; "Colour" has none, so it touches the Emoji and Name boxes above it.

Both are in `src/cairn/web/templates/projects/form.html` and the dialog's rules in
`src/cairn/web/static/css/cairn.css`, confirmed on `main` (`9f100dc`): the visibility label is the
`<legend>` of `fieldset.field.segmented`, the element that carries the pill's background; the
swatches fieldset follows `div.project-form__name`, so `.field + .field` doesn't reach it, and
`.dialog fieldset { margin: 0 }` outranks the form's `.stack` gap. These are the seed's
suspected mechanisms and stay unverified until the plan step.

The defect is **pre-existing**: the markup and the rules came in together with the first
project views (`09b58fd`), before the repo adopted the factory, and haven't changed since. A
screenshot of the spike's new-project dialog already shows both.

The same `.segmented` switch is used for the theme in Settings, where its label is hidden for
screen readers only, so nothing overlaps there.

## Outcome / vision

Each label in the dialog sits above its control with the dialog's usual gap, so the form reads as
a column of labelled fields: in both themes, at desktop and phone widths. Nothing else about the
dialog or the switch changes.

## Acceptance criteria (the contract)

- **R1** — WHEN the new-project or project-settings dialog is open, the "Who can see it" label
  SHALL sit entirely above the visibility switch, with none of the switch's background behind it
  or above it, in the light and dark themes and at desktop and phone widths.
- **R2** — WHEN the new-project or project-settings dialog is open, the "Colour" label SHALL have
  the same gap between it and the Emoji and Name boxes above it as the "Who can see it" label has
  between it and the colour swatches above it, in both themes and at desktop and phone widths.
- **R3** — The theme switch in Settings SHALL look and behave as it does on `main`.
- **R4** — WHEN Admin → Teams shows a team form, the "Colour" label SHALL have the same gap between
  it and the Name and Description boxes above it as the form keeps between Name and Description,
  in both themes and at desktop and phone widths. *(Added 2026-12-02, foreman's ruling at review.)*

## Non-goals (no-gos)

- **Other forms and dialogs.** The field dialog (`fields/add.html`) keeps its spacing, and so do
  the team form's swatches themselves; a defect found elsewhere is seeded, not fixed here. The
  team form's gap above "Colour" is R4's (amended 2026-12-02, foreman's ruling at review).
- **Restyling the switch.** Its choices, their sizes and their 44 px touch targets on a phone stay
  as they are; only where the label sits relative to it changes. The pill around them takes the
  `.segmented` component's own padding, as the Settings theme switch does (amended 2026-12-02,
  foreman's ruling at review).
- **What the controls do or how they're announced.** They stay radios grouped under their label,
  and saving the dialog behaves as today.

## Clarifications

None open. The seed's scope (the two labels, both themes, desktop and phone) is kept as written;
R3 turns its note to check other `.segmented` uses into a contract. Shape gate pre-ruled by the
foreman for this small fix (2026-12-02).

- **2026-12-02, foreman's ruling at review (cycle 1, F1).** The visibility pill follows the
  `.segmented` component's own padding (3 px), matching the Settings theme switch. Its zero
  padding on `main` was a cascade accident (`.dialog fieldset { padding: 0 }` outranking
  `.segmented`), not a rule about dialogs. The non-goal *Restyling the switch* no longer promises
  the pill's old size. No code change for F1.
- **2026-12-02, foreman's ruling at review (cycle 1, seeded observation).** The team form in
  Admin → Teams has the same defect by the same cause: `.team-form fieldset { margin: 0 }`
  outranks the form's `.stack` gap, so "Colour" touches the boxes above it (0 px). It is fixed
  in this cycle by the same construction as the dialog's rule, and R4 is added for it; the
  non-goal *Other forms and dialogs* is narrowed to match.

## Related materials

- Seed: `issues/project-dialog-spacing.md`
- Source: `src/cairn/web/templates/projects/form.html`, `src/cairn/web/templates/account/theme_form.html`,
  `src/cairn/web/static/css/cairn.css` (`.dialog fieldset`, `.field + .field`, `.stack`,
  `.swatches`, `.segmented`).
- Prior art: `fields/add.html` puts its choices in a `div` inside the fieldset, under the legend.
