# Review: team-pill-ellipsis

## Cycle 1: foreman, at b77a428 (2026-12-03)

A foreman-scoped review: the change is one shared rule and the removal of the per-place
overrides it makes redundant (`src/`: +22 / −21), with a probe that measures every pill in every
place the GOAL names.

- **Construction.** `.pill` is `inline-block; vertical-align: top`, so every pill ends in an
  ellipsis by the one rule. The lane head's, the list cell's and the narrow rows' own ellipsis
  rules and `.project__readonly`'s flex box are gone. The lock icon takes its own margin. The pane
  wraps its values whole by one rule (`.fields .pill`), a value picker opened in the pane
  excepted.
- **R1–R7:** `verify/pill_probe.py` at 1440, 1024 and 375 px, light and dark: 150 defects on
  base (mid-letter cuts, a pane that scrolls sideways, an editor's remove button pushed out of
  sight, a team card wider than the page), 0 on head. The new smoke step (pills, port 8806) is
  red on base with "cut mid-letter: pill task-row__team …" and green on head.
- **R8:** `verify/r8.sh --compare`: 594 pills that fit, in both trees, 0 moved. `middle` was
  measured and rejected (0.62 px); dropping the lock's margin moves 12.
- **Gate:** ruff; pytest 5,303, 0 failures (240.9 s; base 237.6 s); the smoke alone under the
  lock, 23 of 23; row goldens unchanged.
- **Screens:** `gate/pane-375-light.png` reads as intended: long values wrap inside their colour,
  and the owning-team select ends in an ellipsis.

## Foreman ruling (2026-12-03)

Approved.
