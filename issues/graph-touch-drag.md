---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Drag a graph node by touch on a tablet

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The graph (`spec/graph-view/`) draws on any screen from 720 px wide, tablets included, but its
drag answers only a mouse or a pen. On a tablet a finger scrolls the canvas and opens a node, and
the date changes in the pane, one task at a time.

## Why it was deferred

The foreman's ruling at `graph-view`'s plan sign-off (2026-12-03, its GOAL Q-T, option (A)): the
hold-to-drag code can't be checked by any gate before the first release, and the graph was
already the larger cycle. Not a defect: the graph as shipped drags by mouse and pen by design.

## Outcome / vision

On a tablet, a person who may change a task presses and holds its node for a moment, then drags
it sideways to another day, as a mouse does. A quick swipe still scrolls the canvas, and a tap
still opens the node.

## Sketch of the acceptance criteria

- **R1** — WHERE a person may change a task's content, on a touch screen at 720 px or wider, a
  hold of about 300 ms on its node SHALL start the same drag a mouse starts, with the same snap,
  route, activity row and put-back.
- **R2** — A swipe that starts without the hold SHALL scroll the canvas, and a tap SHALL open the
  node, as today.

## Notes

- Option (C) of `graph-view`'s Q-T: Chromium honours `touch-action` only on the `<svg>` or its
  wrapper, not on a node (`spec/graph-view/research/02-client-drag-morph.md` §4), so the hold uses
  a non-passive `touchmove` that cancels scrolling only once the hold has fired (Sortable's
  `delayOnTouchOnly` approach).
- Open for shaping: the hold's length; a visual cue when the hold fires; how a gate checks it
  (a WebKit touch step, or a real tablet at the gate).
- Found by: the `graph-view` plan's adversarial review, 2026-12-03.
