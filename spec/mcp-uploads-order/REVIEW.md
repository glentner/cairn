# Review: mcp-uploads-order

## Cycle 1: blind, at 56e4876 (2026-12-04)

One fresh reviewer worked from:
- the GOAL;
- the rubric and the mutation guide;
- the diff against 37d5aac (the head of `mcp-subtasks-sections`, which this branch stacks on),
  with `spec/` excluded.

It ran the gate (pytest 5,743) and the full smoke alone under the lock, 26 of 26 in Chromium and
in WebKit. It drove a real `cairn serve` as an owner, an editor, an assignee, a viewer and an
outsider: 55 placing steps match between REST and MCP (answers, state, activity rows, homes);
uploads match a multipart upload of the same bytes and name; refusals read alike on both, with
the rule before decoding and nothing written on any refusal or past the cap; the transport's
4 MiB limit holds (a 3,145,611-byte file is the largest one request carries). The web's task
drop, 30 cases against an export of 37d5aac, is identical except the ruled subtask exception;
the web's uploads are identical. The AGENTS.md § 6 amendment says what the code does. It planted
42 mutants: 35 killed, 3 equivalent or race-only, 4 survivors graded below. Evidence is in
`.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED (test gap) | `db/tasks.py:545-553`, `section_order`'s subtask and trash filters | Mutants dropping either filter survive: then a place the task already has (a trashed task between, or a parent's subtasks after it) writes a position change and an activity row. HEAD writes nothing. Breaks R4's no-op on input that is common. |
| F2 | MEDIUM, CONFIRMED (test gap) | `api/write.py:223-224`, `_move`'s subtask check | Mutant `move-no-subtask-check` survives: an editor's `section_id` on a subtask answers 200 where base and HEAD answer 400 with the subtask sentence. |
| F3 | MEDIUM, CONFIRMED (test gap) | `api/attachments.py:202`, `clean_name` | Mutant `name-uncleaned` survives: an MCP name with stray spaces or a newline is stored as sent, an empty or 400-character one errors. HEAD stores what multipart stores. |
| O1 | LOW, observation | the MCP `name` | A name with a path keeps it (`dir/sub/report.txt`), while a multipart file name is cut to its last part. Q1 says the MCP name is "as the multipart upload's file name". |

Equivalent: `mcp-after-not-as-sent`. Race-only: `place-no-rule`, `attach-no-second-rule` (each
removes a re-ask the caller has just made).

**Requirements.** R1–R7 met by the code; R1, R4, R5 under-tested (F1–F3). No finding is in a
high-blast-radius path. **Scope.** None.

## Foreman ruling (2026-12-04)

Changes requested.

- **F1, F2, F3:** pin each with a test that the surviving mutant fails: a no-op with a trashed
  task between and with subtasks after it; a subtask given its own `section_id`, by an editor
  and by a viewer; MCP names with stray spaces, a newline, empty, and over the length limit,
  each stored as the multipart route stores it.
- **O1:** Q1 governs: the MCP `name` is a file name, so it is cut to its last part as a
  multipart file name is. One test.
- **Race-only mutants:** noted, no seed: they remove re-asks kept as defence in depth.

## Cycle 2: blind fix check, at 1be53e1 (2026-12-04)

A fresh reviewer checked the fix (f8c66ec..1be53e1) against cycle 1's findings and the ruling,
reusing cycle 1's harnesses. Gate green (pytest 5,755); the smoke alone under the lock, 26 of 26
in Chromium and in WebKit. Evidence is in `.local/review2/`.

- **F1, F2, F3, O1:** carried out. The four survivors are killed, and four new mutants on the
  name's cut (no cut, cut but uncleaned, multipart's own cut, POSIX-only) are killed too; the
  tests' oracles are the contract's (a multipart upload of the same file name; nothing written;
  the subtask sentence).
- **MCP names on a real server:** 16 names as an editor and as an assignee, against a multipart
  upload of the same file name: name, type, size and activity match (a tab's mismatch came from
  the probe's client and dissolves with a browser-style body).
- **Nothing else moved:** placing, 56 steps alike on REST and MCP and equal to cycle 1; the web's
  drag equal to cycle 1 and to base except the two ruled subtask posts; uploads equal to base.
- **The ruling's wording:** it said a viewer giving a subtask `section_id` gets the rule's
  sentence; base answers the subtask sentence first, and R4 ("exactly as today") requires that,
  which is what the builder pinned. No finding.
- `web/mcp.py` changes only the `name` argument's description, which is accurate.

No findings.

## Foreman ruling (2026-12-04)

Approved. The ruling's viewer wording was mine and wrong; the build followed base, as R4 asks.
