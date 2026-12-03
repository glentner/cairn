# Research 03: drawing a milestone (the diamond, the count, the pane control, the smoke)

Read on `origin/main` (0b5510a), plus the signed-off plans of `task-dependencies` and
`list-region-refresh` (not on `main`). Line numbers are `origin/main`'s. Measured in a throwaway
copy of `main` served locally, with the proposed CSS and markup injected into real pages, in
Chromium at 375 × 812 (touch) and 1280 × 900.

## 1. The tick, and the diamond

**Today.** `.tick` (`cairn.css` l. 913–948) is a 20 px box with `border-radius: 50%`, a 1.5 px
`--ink-3` border, and a 14 px SVG check that shows on hover or when checked. Checked fills
background and border with `--tint-dot`. The bloom is `::after` (l. 940, `inset: -1.5px; radius
50%`) and is animated by `.just-done`: `check-fill` animates `transform: scale`, and `bloom` a
spreading box-shadow (l. 946–957). The still variant is a dotted border with no hover
(l. 1552–1555, 1651–1654). The 44 px hit ring is `button.tick::before`, a 44 px circle centred
by translate, under `(pointer: coarse), (max-width: 719.98px)` (l. 2237–2242). Sizes: 18 px in
`.done-btn` (l. 979) and `.subtask` (l. 1144). On a phone, `.list__task > .tick` sits in a 28 px
grid column with `justify-self: center` (l. 2123, 2289).

**Proposal: one modifier, `tick--milestone`, about 5 lines of CSS:**

```css
.tick.tick--milestone { width: 15px; height: 15px; border-radius: 3px; rotate: 45deg; }
.tick--milestone svg { rotate: -45deg; width: 12px; height: 12px; }
.tick--milestone::after { border-radius: inherit; }
:is(.done-btn, .subtask) .tick.tick--milestone { width: 13px; height: 13px; }
```

- **Why the `rotate` property and not `transform`.** The individual `rotate` composes with
  `transform`, so `:active`'s `scale(0.88)` and `check-fill`'s `scale` keep working on the
  diamond without new keyframes. The bloom's `::after` rotates with the element, so it blooms
  as a diamond.
- **Why the selectors.** `.tick.tick--milestone` and the `:is(…)` rule beat `.done-btn .tick` and
  `.subtask .tick` (both 0,2,0) wherever the block sits in the file.
- **Measured (both widths, light and dark).**
  - The layout box is 15 px and the drawn diagonal is 21.2 px. A row is 52 px at 375 px and 40 px
    at 1280 px, whether it has a diamond or a circle.
  - The check stays upright, and the dotted still variant reads as a dotted diamond.
  - Checked fills in the tint.
  - At 375 px the `::before` ring answers `elementFromPoint` at ±21 px on both axes. A circle
    stays a circle when rotated.
  - The bloom wasn't captured in motion. That `rotate` composes with `transform` is defined by
    the spec.
- **For the smoke.** Playwright's `bounding_box()` returns the rotated box (21.2 px). Line ticks
  up by their centres, not by their left edge as `subtasks.tick_left` does (`tests/browser/
  subtasks.py` l. 161).

**Every place a `.tick` is drawn on `main`:**

| Where | File:line | What it draws |
|---|---|---|
| A row in every list | `components/task_row.html:45` → `check.html` | button, or still for a viewer |
| A subtask line in a parent's pane | `components/subtask.html:4` → `check.html` | the same |
| The pane's pill | `components/done_button.html:5`, `:13` | an inner `span.tick`, `aria-hidden` |
| Keyboard `x` | `static/js/cairn.js:84` | `button.tick`; unaffected |

`check.html` has exactly two callers. `picker__tick` (`view_control.html`, `fields/picker.html`)
is a different class.

**One rule, "a milestone's tick is a diamond":**
- `check.html` takes `milestone` from its caller: `task_row.html:45` adds
  `milestone=task.milestone`, and `subtask.html:4` adds `milestone=sub.milestone`.
- `done_button.html` reads `detail.milestone`.
- `task-dependencies`' entry ticks take it from the entry, if § 7 says so.

The CSS is the one rule; each drawing site adds a single conditional class,
`{% if milestone %} tick--milestone{% endif %}`. Callers must pass `milestone` explicitly.
The environment uses the default `Undefined`, which is falsy, so a missing pass silently draws a
circle. `trim_blocks` and `lstrip_blocks` are on (`web/__init__.py:86–87`).

Where the value comes from is §1/§2 of the store research: rows read `_ROW_COLUMNS`, while
subtask lines and the pill read `_DETAIL`'s `t.*`.

## 2. Accessible names (fewest branches)

The changes need one `{% set %}` and no new `{% if %}` blocks.

- **`check.html` button:** `aria-label="Mark {{ 'milestone ' if milestone }}{{ 'incomplete' if
  done else 'complete' }}"` → "Mark milestone complete" / "Mark milestone incomplete".
- **`check.html` still:** `{% set state = 'completed' if done else 'not completed' %}` and
  `aria-label="{{ ('Milestone, ' ~ state) if milestone else state | capitalize }}"` →
  "Milestone, completed" / "Milestone, not completed". Ordinary ticks keep "Completed" /
  "Not completed".
- **`done_button.html`:** keep the visible text. When `detail.milestone`, append `<span
  class="sr-only"> (milestone)</span>` in both branches, giving "Mark complete (milestone)",
  "Completed (milestone)" and "Not done yet (milestone)".
  - The visible label stays first in the name (label-in-name).
  - Measured at 375 px: the pill stays 136 px wide and `.detail__bar` stays 375 of 375, with
    nothing overflowing. The back label is already cut to "Summ…".
  - A visible "Mark milestone complete" would add roughly 60 px to a bar that is already full.

No code test asserts these names. Only goldens hold them (§ 6).

## 3. The count on the row

**The subtask count today.** `task_row.html:53–57` draws `span.task-row__subs` (`title="Subtasks
done"`): a hook glyph and then "done/count". Its CSS is `flex: none`, 12 px, `--ink-3`
(`cairn.css` l. 806–811). It has no aria-label, so it is read as "0/3".

**Proposal.** Put the count in the blocked mark's slot: inside `.task-row__name`, directly after
the title, before `__subs`. Never make it a direct child of `span.list__task`, whose children are
grid cells (l. 652–672, 2122–2124). The template carries one either/or:

```jinja
{% if task.milestone %}{% if total %}<span class="task-row__progress" role="img"
  aria-label="{{ done }} of {{ total }} done" title="{{ done }} of {{ total }} done">{{ done }}/{{ total }}</span>{% endif %}
{% elif <task-dependencies' mark condition> %}…mark…{% endif %}
```

The CSS is one rule:
`.task-row__progress { flex: none; font-size: 12px; color: var(--ink-2); font-variant-numeric:
tabular-nums; }`. Tabular numerals are already used by `.lane__count` and `.section__count`.

**Don't reuse `.task-row__subs`.** On a parent milestone, two elements would carry the class, and
`subtasks.count_of` (`tests/browser/subtasks.py` l. 164) reads `.task-row__subs` through a
strict locator, so it would fail on two matches. A reader would also see two identical-looking
counts.

**Telling the two counts apart.**
- The subtask count keeps its hook glyph and `--ink-3`. The milestone count has no glyph, uses
  the stronger `--ink-2`, sits first, and sits beside the diamond.
- Screen readers hear "3 of 5 done" against "0/3".
- Alternative: give the count `task-dependencies`' hourglass glyph, so "waits on" reads the same
  as the mark it replaces. But "⧗ 5/5" still says "waiting" when the milestone is ready.
- This is a human check, in light and dark.

**Measured at 12 px.**

| Element | Width |
|---|---|
| "3/5" | 18.8 px |
| "12/12" | 33.9 px |
| The subtask count "0/3", with its glyph | 32.8 px |

At 375 px, with a 66-character title plus "12/12" plus a subtask count:
- `.task-row__name` stays 237 px (scrollWidth equals clientWidth). The title input shrinks
  first, and a viewer's `__title--text` ellipsizes (l. 1560–1564).
- The row stays 52 px.
- `documentElement` and `.view` are 375 of 375.

In My Tasks, 9 rows got a long title and "12/12" beside the parent name and project chips. At
375 and at 1280 px none grew and none overflowed. Note that R3 shows the count on a completed
milestone too ("WHILE … has a blocker"), unlike the mark, which shows only on open tasks.

## 4. The count in the pane

Recommendation: put it in the "Blocked by" heading of `task-dependencies`'
`components/task_dependencies.html` (not built yet).
- The pane's section labels are `h3.detail__label` (`task_detail.html:116`, `:121`).
- Markup: `Blocked by <span class="faint" role="img" aria-label="3 of 5 done">· 3/5</span>`.
- It sits beside the entries it counts, and it appears exactly when entries exist.
- It can be computed in the template from the pane's own `blocked_by` list, with
  `selectattr("completed")`. That list is already visible-only and live (their R4), so the pane
  needs no new read.
- Measured by injecting "· 12/12" into the Subtasks heading at 375 px: no overflow.

The bar beside the pill is the costlier spot. It is already full at 375 px (§ 2).

## 5. The pane control (R1)

**Precedents.**
- In `<dl class="fields">` (`task_detail.html:64–111`), a content property such as Due (l. 88–98)
  is a control under `may_task` and otherwise plain text in a `dd`. "No date" is `span.faint`,
  styled to 32 px by l. 1576.
- The yes/no-like controls in Cairn:
  - `aria-pressed` buttons: `done_button.html:11` and Show completed at `projects/list.html:50`.
  - The `.segmented` radios: `account/theme_form.html`, and `projects/form.html:38` (a `div`).
  - `.segmented span` is already 44 px tall on a phone (l. 2231).

**Recommendation: a two-option segmented "No | Yes".** Put it after Start, since it is content
(B19 `may_task`) like Due and Start.

```jinja
<dt id="milestone-label-{{ detail.id }}">Milestone</dt>
<dd>
  {% if may_task %}
  <div class="segmented" role="radiogroup" aria-labelledby="milestone-label-{{ detail.id }}">
    {% for value, label in (("0", "No"), ("1", "Yes")) %}
    <label><input type="radio" name="milestone" value="{{ value }}"{% if (value == "1") == (detail.milestone | bool) %} checked{% endif %}
                  hx-post="/t/{{ detail.id }}" hx-trigger="change" hx-swap="none"><span>{{ label }}</span></label>
    {% endfor %}
  </div>
  {% else %}<span id="milestone-{{ detail.id }}">{{ "Yes" if detail.milestone else "No" }}</span>{% endif %}
</dd>
```

- **What it sends.** `POST /t/{id}` with `milestone=0|1`, plus the pane's inherited `hx-vals`.
  It answers `redraw`, which overrides the swap through `HX-Retarget`/`HX-Reswap`, as for Due.
- **Size.** About 12 template lines and 0 CSS lines.
- **Use a `div`, not a `<fieldset>`.** Injected as a fieldset, it drew the browser's frame
  (`.theme-switch` resets it at l. 567).
- **Measured.** At 375 px the labels are 50 × 44 and 54 × 44, with no overflow. At 1280 px they
  are 29 px tall.
- **Editor and viewer read the same words.** The editor's choices are No and Yes; the viewer
  reads the chosen one.
- **Risks, for the smoke.**
  - Arrow keys post on every move. The theme switch does the same.
  - The morph must carry `checked` onto the radios after the redraw.
  - A 400 doesn't reset a radio: `cairn.js:281` resets `value`, not `checked`.
- **Not chosen:**
  - A single `aria-pressed` "Milestone" button keeps a constant name, but it needs a glyph to
    show its state and reads differently from the viewer's Yes/No.
  - A native checkbox posts nothing when unchecked unless `hx-vals` is used, and it needs a ring
    to reach 44 px.

## 6. Goldens and the smoke

**Goldens** (`tests/test_row_html.py`).
- `normalise` collapses whitespace (l. 351), and trimmed blocks leave no residue. So the
  conditional class, the label expressions, the pill's `sr-only` and the row count change **no**
  golden for ordinary tasks.
- **R1's dt/dd row changes every golden that draws the pane.** On `main` those are the 7 files
  with `class="fields"`: `task-full.tom`, `task-full-mine.ivy`, `add-home-mine.owen`,
  `remove-home-mine.ivy`, `restore.uma`, `restore-mine.uma` and `trash-subtask.uma`.
  `list-region-refresh` will add more, because every redraw answer with a pane draws it. Rewrite
  them in their own commit (`CAIRN_GOLDEN=write`).
- **New cases use `prepare=`** (l. 389), not the `matrix`. Editing the matrix would change every
  list golden.
  - Mark `parent` a milestone (it has the subtask `child`, so both counts share a row).
  - Give it blockers: one done, one open, `hidden` (Budget, not visible to `oz`) and `binned`
    (trashed). The count then proves R3's visibility rule.
  - Cases:
    - `milestone-list.tom` (button diamond plus count) and `milestone-list.oz` (still diamond
      and its name).
    - `milestone-mine.asa`, and the team or person page.
    - `milestone-task.tom` (the control, the diamond pill and the heading count) and
      `milestone-task.oz` (plain "Yes").
    - A parent's pane with a milestone subtask line.
    - `mark-milestone.tom`: `htmx_post(task_url(...), in_list(milestone="1", from="pane"),
      pane_open=...)`, the redraw answer.
  - `test_every_golden_is_a_case` (l. 744) needs one case per new file.

**Smoke.** A step module is laid out like `tests/browser/columns.py` and `subtasks.py`:
- a docstring with its command lines;
- `PORT`, `DESK`, and `PHONE = 375 × 812`;
- `seed(data)`, built on `step10.seed` or `subtasks.seed` plus `cairn.db` calls;
- one `milestones(browser, base, world, shots)` that prints `ok name: what`;
- `main()` with `--port`, `--shots` and `--headed`, serving through `step10.serve`
  (`step10.py:140`).

Wiring into `smoke.py`:
- the import at l. 58;
- the port constants at l. 60–63 (8798 is taken; 8799 and 8800 are planned);
- `MILESTONES_PORT = 8801`;
- a `step21` copied from `step18` (l. 853–872);
- the `steps` list (l. 1577–1595).

Helpers:
- `step10.no_sideways`/`subtasks.no_sideways` compare `documentElement.scrollWidth` with
  `innerWidth`.
- At 375 px also assert `.view`'s scrollWidth ≤ clientWidth, as `columns.py` l. 382–390 does.
  At desktop the list may scroll sideways for its columns.
- `sorting.phone` gives 375 px with touch.

Touch targets:
- A real box is measured with `bounding_box()["height"] >= 44`.
- A `::before` ring is probed with `elementFromPoint` at ±21 px (`subtasks.py` l. 362–369).
- The diamond uses the ring; the segmented labels are real boxes.

Shots: light and dark × desk and phone, over the list and the pane, with `shoot(…, full=)`
(`subtasks.py` l. 172, l. 411–420), for 8 images.

## 7. Dependency entries (facts, not a decision)

**What they draw.** `task-dependencies` PLAN § 2 "The pane" draws each Blocked by and Blocking
entry as a still `tick tick--still` (`role="img"`, its completion) followed by the title as a
button that opens the task's pane. It is never `check.html`. The palette draws no tick at all
(`palette/results.html`).

**Round (as planned).** Costs nothing.
- The non-goal covers "places that name a task without drawing its row". An entry is a ticked
  line, closer to a subtask line, which R2 does cover.
- The "Blocking" list is where a task shows the gate it feeds.
- With a round tick, a milestone that waits on another milestone (the transitive non-goal) shows
  that gate as a chore.

**Diamond.**
- One more field on each entry: `schemas.Dependency` and `dependencies.of_task` select the mark.
  That is SQL, outside this brief.
- One conditional class, plus the same still label as § 2.
- One golden case. About 3 template lines.
