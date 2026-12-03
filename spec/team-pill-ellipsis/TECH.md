---
slug: team-pill-ellipsis
title: A pill too long for its place ends in an ellipsis
kind: fix
appetite: small
status: in_review
branch: fix/team-pill-ellipsis
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Every pill a block; the pane wraps; the editors list, team cards and titles
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  - R7
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -I spec/team-pill-ellipsis/verify/pill_probe.py --out .local/team-pill-ellipsis/gate && sh spec/team-pill-ellipsis/verify/r8.sh && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: b77a428
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — A pill too long for its place ends in an ellipsis

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/team-pill-ellipsis/TECH.md`);
the checklist below is the work. `code-build` runs its `verify:`, updates state with
`set_phase.py`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md): R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md); the prototype is
  [`research/prototype.patch`](research/prototype.patch).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md`: it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code
  and the `TECH.md` state change. The branch commit subject is code-build's
  (`$KB/skill/code-build.md` → Step 6), not restated here; branch commits are squashed away at
  `code-publish` per the profile's `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body ends with an attribution naming the actual harness, model, and variant.
- A change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`).

---

## Phase P1 — Every pill a block; the pane wraps; the editors list, team cards and titles
**Satisfies:** R1–R8 · **Depends on:** —
**Goal:** every pill too long for its place ends in an ellipsis, the pane shows a value whole,
nothing scrolls sideways, and a pill that fits doesn't move.

- [x] Red first: add `tests/browser/pills.py` (PLAN §2, "The smoke step") and show it failing on
      the base for the row's owning-team pill, "cut mid-letter"; keep the log in
      `.local/team-pill-ellipsis/`.
- [x] `cairn.css`: `.pill` becomes `display: inline-block; vertical-align: top` (no
      `align-items`, no `gap`); `.pill .lock` gains `margin-right: var(--s1); vertical-align:
      -1px`.
- [x] Delete what the shared rule makes redundant: `.lane__value .pill`'s display, max-width,
      overflow and text-overflow; `.fcell .pill` and its comment; `display: inline-block` in both
      narrow `.task-row__team` rules; `.project__readonly`'s flex rule.
- [x] The pane: `.fields .pill:not(.picker .pill) { white-space: normal; overflow-wrap:
      anywhere; }` beside
      `.fields dd`; `text-overflow: ellipsis` on `.fields select.pill-select`.
- [x] The editors list: `<span class="editors__name">` around the team's name in
      `projects/editors.html`; `.editors__name { overflow: hidden; text-overflow: ellipsis; }`
      beside `.editors__team`.
- [x] Admin → Teams: `.team-list` gets `grid-template-columns: minmax(0, 1fr)`;
      `.team-card__name { min-width: 0; flex-wrap: wrap; overflow-wrap: anywhere; }`.
- [x] Titles: `title` on the three pill spans of `fields/picker.html`, on
      `admin/team_card.html`'s pill, and on `components/team_field.html`'s select while it holds
      a team. `tests/test_team_field.py`'s `picker_items` reads a pill
      with attributes after its class (grep `tests/` first; nothing else matches the markup).
- [x] Register step 23 in `tests/browser/smoke.py` (import, `PILLS_PORT = 8806`, the method, the
      list entry, the docstring's step and port lines), in `AGENTS.md` (the command line, the
      smoke's port range 8791–8806) and in `README.md`'s smoke paragraph (amended in build: it
      lists every step and the port range).
- [x] Goldens: `tests/test_row_html.py` passes unchanged; if a golden moves, rewrite it with
      `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py` in a commit of its own.
- [x] See the gate fail once: mutate `.pill .lock`'s margin away and confirm `r8.sh` reports the
      Private and View only pills moved; restore and confirm with `cmp`.
- [x] Before and after screenshots of the pane, the row, the editors list and the team card at
      375 and 1440 px, from `pill_probe.py` runs on the base and the head, in
      `.local/team-pill-ellipsis/`. For a human: a wrapped pill's look in the pane.
- [x] Deferral ledger: every deferral named in this file, PLAN and the commit bodies has an
      `issues/` seed and a `ROADMAP.md` entry. The plan filed one: the person page's team chip,
      `issues/person-team-chip-ellipsis.md`.
- **Verify:** the frontmatter's `verify:`. The smoke, its last step, runs alone under the
  foreman's shared smoke lock; `pill_probe.py` uses port 9201 and `r8.sh` 9206 and 9207.
- **Touches:** `src/cairn/web/static/css/cairn.css`, `src/cairn/web/templates/fields/picker.html`,
  `src/cairn/web/templates/admin/team_card.html`, `src/cairn/web/templates/projects/editors.html`,
  `src/cairn/web/templates/components/team_field.html`,
  `tests/browser/pills.py`, `tests/browser/smoke.py`, `tests/test_team_field.py`, `AGENTS.md`,
  `README.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase.
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command; never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[fix]` commit; stop and report.
