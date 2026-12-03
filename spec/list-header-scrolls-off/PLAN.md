# PLAN — Keep the project header in view when the list scrolls sideways

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The lean path: no research fan-out;
> the prototype's diff is [`research/prototype.patch`](research/prototype.patch).

## 1. Summary

The list's full-width lines already pin at the view's left edge by one construction in
`cairn.css`: `position: sticky` at a `left` that lets them move as far as the task column, then
held to the view's width. The header and the archived notice can't join it as they are, because
their parent, `.project`, is exactly the view's width and a sticky box never leaves its
containing block. So from 720 px `.project` takes no box of its own (`display: contents`): the
header and the notice become lines of the view, as wide as it, free to stick over the whole
sideways scroll, and they pin by the same `left`. The empty state joins the list's own pinned
lines as one more of them. One stylesheet block, no script, no template change.

## 2. Design

### 2.1 The pinned lines (`src/cairn/web/static/css/cairn.css`)

All in the `@media (min-width: 720px)` block that pins the list's lines (after `.list__task`):

- `.project { display: contents; }`. The project's wrapper keeps its classes and data
  attributes (its colour's custom properties still inherit through it, `cairn.js` still reads
  its class and `[data-list-url]`), but lays out no box. Its children are laid out as children
  of `.view`: the header and the notice are exactly the view's content width, as before, and
  their sticky constraint is now the view's own scrollable area, which runs on past the list by
  an open pane's width (`.list::after`), so they hold at every scroll, the pane open or not.
- `.project > :is(.project__header, .project__archived) { position: sticky; left: calc(4px -
  var(--s6)); }`. With no `max-width`: as lines of the view they are already its width.
- The list's rule keeps its selector and gains `.empty`, and its `left` is written
  `calc(4px - var(--s6) - var(--s2))` (the same −36 px as `calc(-4px - var(--s6))`), so the two
  rules read as one: whatever a pinned line draws starts 4 px inside the view's left edge; a
  list line reaches back over the list's gutter (`--s2`) to get there.
- `.list:not(.list--mine) > .empty { margin: 0 calc(-1 * var(--s2)); }`: the empty state
  reaches out over the gutter as every other full-width line of the list does, so held to
  `100cqi + 2 * --s2` it stays centred on the view's content at the left end and pins with the
  section heads. Without the margin it would sit 8 px right of centre unscrolled.
- The block's comment is rewritten to say this in one paragraph (the lines, the move before
  the pin, the 4 px, `display: contents` and why, the list lines' gutter and `--pane-room`, the
  header lying under an open pane as it does unscrolled).

Measured on the prototype (Chromium, `.local/list-header-scrolls-off/probe.py`): at both ends,
1440 and 1024, mouse and touch, the header sits 32–1160 (1440) unscrolled and 4–1132 pinned; it
moves 28 px, as a section head does; the notice the same; the empty state 24–1168 unscrolled
(centred on 32–1160) and −4–1140 pinned (its mark, title and hint inside the view); with a
pane open at the right end the header's name and sort control in view. Its top is unchanged at
every width; the phone is untouched.

### 2.2 The checks (`tests/browser/columns.py`, step 18)

- `seed`: a Winter Fair with the fair's eight columns, a long name and no tasks, archived.
- `SHAPES`: 1440 × 960, 1024 × 800, and 1024 × 800 with touch.
- Helpers, each asserting and printing what it measured: `header_in_view` (the header inside
  the view and no wider than its content box; its name, where drawn, and each shown control in
  view with nothing over it, by `elementFromPoint`); `at_rest` (unscrolled, the header's box is
  the view's content box, as on `main`); `goes_up` (in a 400 px-tall window, scrolled 120 px
  down, the header rose by the scroll and the column names sit at the view's top);
  `header_pins` (left end to right end, in view, and moved as far as the first section head,
  0 < travel < 40); `menu_beside` (the sort and group menu opens 0–8 px under its control,
  lined up with it, after the toggle's placement and animation; Escape closes it);
  `lines_in_view` (the notice, its Unarchive button, the empty state's mark, title and hint:
  exactly five, each in view with nothing over it).
- `page_lines(shape)` runs them on the fair and the Winter Fair, at both ends; `columns` calls it
  for each shape (`ok page-lines` per shape), checks the Bake Sale's header `at_rest`
  (`ok header-rest`), the header's name and sort control in view with the pane open at the right
  end (inside the existing `heads-in-view`, after the pane's view transition, which hit-tests
  every point to `<html>`), and the phone's header box is the view's content box.
- `drag-scrolled` takes its hold after hovering the dragged row, as `drag` itself does first:
  Playwright's hover scrolls the row's middle into view, and the right end now lies 24 px
  further (deviation 1). The check still proves the drag itself doesn't scroll the view.
- Screenshots with `--shots`: `columns-header-1440`, `columns-header-1024`.

`spec/list-header-scrolls-off/verify/each_check.py` runs the same helpers one by one and prints
each verdict, for the red-on-base evidence (step 18 stops at its first failure).

### 2.3 Docs

`docs/architecture.md`'s width paragraph names the header, the archived notice and the empty
state among the lines pinned at the view's left edge. `tests/browser/smoke.py`'s step 18
summary names 1024 among its widths (one string).

### Design fit

- **Seam:** the list's pinned-lines rule in `cairn.css` (`list-wide-columns`).
- **Adds:** a project's wrapper takes no box from 720 px, so its header and notice are lines of
  the view and pin by the same rule.
- **Cost:** about +6 / −1 production lines in `cairn.css`, plus the comment's rewrite; no
  Python, template or script.
- **Case analyses:** none grown. The alternative that grew one (a wrapper sized to its list and
  extended by an open pane, §4) was rejected.
- **Deleted:** none; nothing becomes redundant.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `.project { display: contents }` and the header's sticky `left` (§2.1); `header_pins`, `header_in_view`, the pane check |
| R2 | nothing passes over the pinned header, and `place()` reads the control's live box; `header_in_view`'s `elementFromPoint`, `menu_beside` |
| R3 | the notice in the same rule as the header; `lines_in_view` |
| R4 | `.empty` in the list's rule, with the gutter margin; `lines_in_view` |
| R5 | the rules change no box at the left end (the header and notice are still the view's width, the empty state centred); `at_rest` on the fair and the Bake Sale, `goes_up` |
| R6 | every rule inside `@media (min-width: 720px)`; the phone check and step 18's phone checks |
| R7 | the checks in step 18 at `SHAPES`, both ends, the step's console watch |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before the design (from the GOAL) and again against it. Touched: § 8 and § 9, and
§ Conventions. No high-blast-radius path is touched (`cairn.css`, `columns.py`, docs).

- § 8 Built for every width (B18) — the rules apply from 720 px only; the phone keeps its
  layout; no control moves under a hover or a key; touch targets unchanged.
- § 8 Vendored only, the service worker by `assets.VERSION` — no new asset; `VERSION` digests
  `static/` itself, so the stylesheet's new digest rides in with no edit (coupled core:
  `assets.py` needs none).
- § 9 Tests — the Winter Fair is made up; the step binds 127.0.0.1 on its own port; no goldens
  change (no HTML changes).
- § Conventions — `docs/architecture.md` changes in the same commit as the behaviour; no spec
  ids under `src/` or `tests/` (gated); signed commits without trailers.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. A wide list's right end lies 24 px further: the view's right padding (32 px) now follows the list, less the 8 px its rows already reached into it. The GOAL's non-goals rule out "any change to how the view or the list scroll"; this is the one change, a gutter at the right end matching the left. | The list is now a line of the view, and Chromium adds a scroller's inline-end padding after its in-flow children; before, the list overflowed a view-wide wrapper, which Chromium doesn't pad. | Every design that lets the header stick over the whole scroll gives its containing block the list's width, and so the same 24 px (the fit-content wrapper of §4 did too). A compensating negative right margin on the list would widen a list that isn't wide. The extent isn't an R-ID; the foreman is told at hand-back. |
| 2. `drag-scrolled` holds after hovering the row. | Playwright's hover, which `drag` runs first, scrolls the row's middle into view: 24 px back from the new right end. | Leaving it fails the check on a scroll the test made, not the drag; hovering the grip instead means changing `grouping.drag`, shared by step 15. |
| 3. `tests/browser/smoke.py` changes one string. | Step 18's summary lists its widths; without 1024 it states a false fact. | Leaving it stale; the Safari cycle owns the file, so the change is one line and the report names it. |

## 4. Rabbit holes (resolved)

- **Why sticky alone does nothing.** `.project` is the view's width (32–1160 at 1440) and the
  list overflows it; a sticky header can't move past `.project`'s box. Measured on `main`
  (`.local/list-header-scrolls-off/why.py`: `.project` 1128 px, the list 2308).
- **A wrapper as wide as its list** (`.project { width: fit-content; min-width: 100% }`, the
  first prototype). It pins the header without a pane, but with a pane open the view scrolls
  on past the list (`.list::after`), past `.project`, and the header was pushed off by the
  pane's width (−416–712 at 1440). Holding it would mean moving the pane's extra room onto the
  wrapper (a margin on the list, a min-width on the wrapper), a second mechanism beside
  `.list::after`, which My Tasks still needs. `display: contents` needs none of it: the
  header's constraint becomes the view's scrollable area, which already includes the pane's
  room.
- **The empty state.** It is a block of the list, as wide as the list and centred on it (on
  `main` its message starts past the view's right edge at 1024 before any scroll). It needs no
  mechanism of its own: it joins the list's rule, with the gutter margin the other lines have.
- **Hit tests during a view transition.** Opening the pane swaps with a view transition, and
  while it runs every point hit-tests to `<html>`; the pane check waits for it, as step 22
  does.
- **Self-review (adversarial, lean):** could the checks pass while the header is broken?
  Mutants of the prototype, each run through `each_check.py --expect fixed`: no
  `display: contents` → 6 red (the header and notice out of view); the header's `left: 0`
  (never moves) → 3 red (`header_pins`: travel 0 against the section head's 28); `.empty` out
  of the list's rule → 4 red (1024, both ends). `menu_beside` is green on `main` because
  Playwright scrolls a control into view before clicking; it guards placement, and R2's red on
  `main` comes from `header_in_view`'s hit tests. `lines_in_view` asserts its five pieces exist
  before judging them, so an empty page can't pass it.

## 5. Risks & open questions

- **Safari and WebKit are unproven here:** the smoke runs Chromium only. `display: contents`
  (WebKit 11.1+) with a sticky child and `cqi` units are all supported there; the Safari smoke
  cycle in flight is the first run that would show otherwise.
- **`display: contents` and accessibility:** `.project` is a plain `div` with no role, so
  nothing leaves the accessibility tree.
- **The Safari cycle may change `columns.py`.** If it lands first, this cycle merges it before
  the build's last gate (the foreman's ruling).

## 6. Verification strategy

- Red on the base: `each_check.py --expect base` with the base's `cairn.css` in place (copied
  aside and restored, `cmp`-checked): `pinned` and `lines-right` red at all three widths,
  `lines-left` red at 1024 with and without touch, the rest green. Dry-run on the prototype:
  19 checks, as expected. The whole step 18 on the base stops at `page-lines` at 1440 ("the
  header is out of view").
- Green: step 18 alone, `each_check.py --expect fixed`, the suite, then the full smoke under
  the shared lock.
- Fail-once: delete `.project { display: contents; }`; `each_check.py --expect fixed` turns red.
- For a person, not a gate: the screenshots at 1440 and 1024 scrolled to the right end (the
  header pinned 4 px inside the view's edge, aligned with the section heads), light and dark,
  and how the pinned header reads beside the passing columns. That is a checklist item in P1.

---

*No `research/` briefs (lean path); the prototype's diff is [`research/prototype.patch`](research/prototype.patch).*
