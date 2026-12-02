# REVIEW — Let a number field's unit be cleared

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** b88bae9  ·  **Base:** main (fe476d5)  ·  **Date:** 2026-12-01
- **Verdict:** approved
- **Cycle:** 1 of ≤3

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **Gate:** ruff check, ruff format and pytest exit 0 (622 tests).
- **Real drive.** `drive.py` ran through `bin/throwaway.sh`, with headless Chromium on the real
  dialog, an editor and a non-editor, and readback through `/api/v1` and the MCP's `list_fields`.
  32 of 32 checks passed. A negative control, the same drive with the fix undone, fails 13.
- **Other field types.** Six non-number fields keep their settings and log nothing.
- **Rights.** A non-editor gets 403, and nothing changes.
- **Mutants.** 10 planted, 8 killed. M2 and M6 are equivalent on every reachable input, because
  every writer stores `{}` for non-number settings.

## Requirement → evidence

| R-ID | Status |
|------|--------|
| R1 | ✅ bare numbers in the lists, the pane and the dialog; API and MCP list `unit: null` |
| R2 | ✅ exactly one `field_activity` row, `"$"` → null |
| R3 | ✅ spaces count as empty |
| R4–R8 | ✅ |

## Findings

None.

## Human-gate triggers

None.
