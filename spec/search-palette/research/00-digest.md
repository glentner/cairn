# Research digest — search-palette

Four briefs, read on `feature/search-palette` at 30ecab4. This is what the plan takes from them,
with each cross-brief question settled once.

| Brief | Topic |
|---|---|
| [01](01-smoke-harness.md) | The browser smoke, its delegated steps, ports and idioms |
| [02](02-client-shell.md) | `cairn.js`, the shell's layout by width, navigation, the comment anchor (probed) |
| [03](03-person-page.md) | The person page modelled on a team's page; every site of R15 |
| [04](04-route-and-marking.md) | The palette's route, marking with FTS5 `highlight()` (probed), long queries, failures |

## Decisions

1. **The route is `GET /palette`**, a fragment-only signed-in GET (04 § 1). It calls
   `cairn.web.api.search.search_for`, the function behind `/api/v1/search` and the MCP tool, so the
   results are the search's by construction (Q19). It needs no CSRF and joins no route walk
   (`tests/test_editing.py` walks unsafe methods only). `/search` stays free: typed into the
   address bar it would read as the results page the GOAL rules out.
2. **It answers HTML, not JSON,** because R4's marks have to follow the index's own reading of
   the query, and only the server has it. The marks come from FTS5's `highlight()` over a
   private in-memory table with the index's tokenizer, matching the same prefix phrases the
   search ran (04 § 2): every probed case marked as the search matches, and the regex and
   client-side alternatives both mark words the search doesn't (`σισ` → Σίσυφος, `strasse` →
   Straße, `a.b` → every word starting `a`). Cost: about 2 ms for a grouped answer.
3. **Marks use exactly the words the search searched.** Nothing in this tree caps a query at
   1,024 characters yet (search's Q12 remediation is in flight, 04 § 2). So `api/search.py`
   gains one function, `searched(q)`, that `search_for` itself calls for its words, and the
   palette marks with it. Wherever the remediation puts the cap, it puts it there, and both
   follow. This is PLAN § 5's first question.
4. **The client uses `fetch`, not htmx, for results** (02 § Risks, 04 § 4): htmx would run a
   view transition and feed the loading tile on every keystroke, toast the route's 400s, and
   follow `HX-Redirect` to `/login` on a lapsed session, losing the box's text (R14). The fetch
   sends `HX-Request: true` (a lapsed session is then a 401, not a followed 302) and
   `redirect: "manual"`, and accepts only a 200 whose root is the palette's fragment.
5. **The client opens a result with `htmx.ajax(…, {target, swap, push})`** (02 § 2): tasks and
   comments into `#pane` (`/t/<id>` answers the pane to any htmx GET), projects, teams and people
   into `#view`. Back is already a full load of the earlier URL (`historyCacheSize: 0`), which
   R9 needs.
6. **The comment anchor needs no scrolling code** (02 § 3, probed): htmx 2.0.11 keeps the
   fragment in the pushed URL and scrolls to it after settle; a direct load scrolls natively. It
   needs a `scroll-margin-top` on the phone, where the sheet's sticky bar would cover the
   comment, and a mark kept by `cairn.js` from `location.hash` and the pane's task id, since
   `:target` doesn't follow `pushState`.
7. **On the phone a task sheet covers the top bar** (02 § 4), so the sheet's bar carries a search
   control too, or R2 fails on every `/t/<id>`.
8. **The person page is `team_page` with one predicate changed** (03 § A, B): a new
   `tasks.for_assignee` (the team read with `assignee_id` in place of `team_id`, served by the
   existing partial index `task_assignee_open`; no migration), settled before rendering, drawn
   with `mine=True`. The email is decided in the handler, because a test forbids templates from
   testing `me.is_admin` (03 § A).
9. **R15 is one line of code** (`api/search.py` `_person`) and three of text: `schemas.py`'s
   comment, `docs/api.md`, and the MCP `search` tool's docstring in `src/cairn/web/mcp.py`, a
   high-blast-radius path, docstring only (03 § F).
10. **Goldens:** the person page adds four new list goldens, and every shell change (the
    palette's dialog, the sidebar's and top bar's controls) rewrites the four `*-full` goldens
    (03 § D). Each lands as a commit of its own (§ Invariants § 9), as list-sort and
    section-groups did.
11. **The smoke gets one delegated step,** `tests/browser/palette.py`, on 127.0.0.1:8797, modelled
    on `sorting.py` (01 § 4): its own seed from `step10.seed`, a wide context at 1280 × 800 and
    `step10.phone` at 393 × 852 with touch, one sign-in per person reused by `storage_state`.
    `ControlOrMeta` follows the host, and so does `navigator.platform`, so the palette picks its
    chord and its hint from `navigator.platform` (01 § 7). Its number is whatever is next when
    it lands: `main` already has grouping as step 15, and subtask-rows adds a 16th.
12. **Long queries go by GET, cut by the client to 1,024 code points** (04 § 3): uvicorn's h11
    caps a request head at 16 KiB, which loopback hides; 1,024 code points of 4-byte characters
    percent-encode to about 12 KB. The search reads only the first 1,024 characters (Q12), so the
    answer is the same.

## Contradictions settled

- **Path:** 04 recommends `/palette`; nothing else proposed one. Taken.
- **Page size for one kind:** 04 suggests 20; Q16 leaves it to the plan, within 50. Taken.
- **Scrolling to a comment:** 02 measured that htmx and the browser already do it; the plan adds
  no scroll call, only the phone's scroll margin, so the two can't fight.
</content>
</invoke>
