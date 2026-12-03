# Review: safari-and-touch

## Cycle 1: foreman and the pull request's own CI, at 5158d0d (2026-12-03)

A foreman-scoped read of the test diff (no `src/` change): Chromium's checks are unchanged, each
WebKit difference is named once in `tests/browser/engine.py` and a run fails on a difference it
didn't declare or a declared one that stopped happening. The pull request's own run (47106978211)
was the real check, and it failed: Linux WebKit (WPE) logs `Viewport argument key
"interactive-widget" not recognized and ignored.` on every page, so step 1 failed and the smoke
stopped there. R2 and R8 not met on Linux.

## Foreman ruling (2026-12-03)

Changes requested (R1): declare the line exactly, per platform; make one CI run show every
failing step; treat any Linux-only difference by the same rules; stop and report anything that
looks like a product fault rather than an engine gap; at most four CI rounds.

## Cycle 2: foreman, at 2848c8f, run 47147533848 (2026-12-03)

- **Linux differences, each declared with its platform and steps:** the viewport warning (exact
  text, Linux WebKit only); step 18's known drag-scrolled mark reproduces on Linux as on macOS.
  Late autofocus at the doors was a test-timing gap: each door now waits for its field.
- **A product fault, found and fixed apart:** a tap on the drawer's scrim did nothing in Linux
  WebKit (a tap clicks only an element that is itself clickable). Fixed by construction in #44
  (the scrim is a button; every delegated click target is a control). Round 5 passed step 10 on
  Linux with it.
- **R8, sharded in this cycle:** with the pills and board steps the WebKit smoke ran past 12
  minutes on a runner, so it runs as two matrix jobs (`--steps 1-17`, `18-25`, `fail-fast:
  false`); each half expects only its own steps' differences, and the gate checks the halves
  cover 1–25 once. Steps renumbered at landing: pills 23 (8806), board 24 (8804), touch 25 (8803).
- **The run:** every check green. WebKit 6m19s and 6m58s, Chromium 8m26s, test shards 2m34s to
  3m04s; 8m31s wall against 15.

## Foreman ruling (2026-12-03)

Approved. A person still runs `docs/iphone.md` on a real iPhone (the scrim tap included) and
checks the step 18 drag seed in desktop Safari.
