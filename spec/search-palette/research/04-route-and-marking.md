# Research 04 — the palette's route, and marking (R3–R6, R14, Q16, Q18, Q19)

Read on `feature/search-palette` at 30ecab4. Probes: an FTS5 lab (Python 3.14.6, SQLite 3.53.1,
FTS5 on), and a throwaway server (`bin/throwaway.sh`, `cairn fixtures`), since stopped.

## 1. Web routes and auth

- **Declaring.** `get = _route(litestar.get)` (`src/cairn/web/http.py:57-67`) wraps the handler
  in `threaded()`. `page()` (`http.py:84-93`) is a whole view. `fragment()` (`http.py:107-109`)
  is a bare partial. Guards are passed through (`guards=[admins_only]`, `routes/admin.py`). A
  route under `ROUTES` that isn't in `PUBLIC_PATHS` (`src/cairn/auth/sessions.py:37-47`) is
  signed-in by default. A session cookie counts only off `/api/` (`sessions.py:50-55`).
- **Signed out (measured).** `not_signed_in` (`src/cairn/web/__init__.py:133-140`):
  - a plain GET answers **302** `Location: /login?next=<path>`;
  - any `HX-Request` header answers **401**, an empty JSON body (`null`) and
    `HX-Redirect: /login?next=…`;
  - `/api/v1/search` with a valid session cookie still answers 401 `{"error":"not signed in"}`
    (Q19 holds).
  - An unknown path answers 404 before auth.
- **`Invalid` on web routes.** Only the `/api/v1` router maps `Invalid` to 400 JSON
  (`api/__init__.py:45-47, 57, 69`). `create_app` has no handler for it
  (`web/__init__.py:121-126`), so if `search_for` raised `Invalid` on a web route, the person
  would get a **500**. Web routes catch it themselves: `_refuse` gives a 400 in `text/plain`
  (`routes/tasks.py:397-399`). The palette's route has to catch it too. Note that `cairn.js:265-273`
  shows any short plain-text 400 from an htmx request in the toast.
- **CSRF.** None on GET: the CSRF middleware checks only unsafe methods. Its `exclude` list
  (`web/__init__.py:94-101`) is irrelevant here. A POST would need `x-csrftoken`, which `<body hx-headers>`
  carries (`templates/base.html:19`). A POST route would also have to join `ALLOWED` in the
  write-route walk (`tests/test_editing.py:706-720, 832-836`). That walk skips GET, HEAD and
  OPTIONS, so a **GET route needs no allow-listing**. No test walks every GET route for a full
  page.
- **Fragment-only GETs already exist:** `/t/{id}/notes` (`tasks.py:522-530`), `/c/{id}`
  (`tasks.py:714-718`), `/c/{id}/edit` and `/f/{id}/edit`. Invariant § 8 exempts a component
  returned by `fragment()`.
- **Path.** Nothing serves `/search`, `/palette` or `/find`. The full `GET` list is in `routes/*`.
  - `sw.js` (`templates/sw.js`) handles only navigations and `assets.SHELL`, so a fetch to any of
    them goes straight to the network and is never cached.
  - `/search` can't collide with `/api/v1/search`, and nothing that checks for `/api/`
    (`actor`, the error handlers) is affected.
  - **Recommend `/palette`** (with `/palette?kind=…` for one kind). It says it is the palette's
    fragment, not a page. Typed into the address bar, `/search` would look like the "search
    results page" the GOAL rules out, and it should stay free for Q16 (b) if that ever comes.

## 2. Marking (R4): recommend (a), FTS5 `highlight()`

**(a) Probe.** The lab uses a private `fts5(text, tokenize='unicode61 remove_diacritics 2')`
(`TOKENIZER`, `db/search.py:48`) and runs:

```sql
SELECT highlight(m, 0, :open, :close) FROM m WHERE m MATCH some(words(q)) AND rowid = 1
```

The output is HTML-escaped first, then the sentinels become `<mark>`/`</mark>`. Results:

| q | text | marked |
|---|---|---|
| `bud rev` | Budget review | `<mark>Budget</mark> <mark>review</mark>` |
| `resume` | Résumé notes | `<mark>Résumé</mark> notes` |
| `RÉSU` | resume RESUMES Résumé | all three |
| `σισ` | Σίσυφος | nothing ✓ (`σίσ` marks it, and also ΣΊΣΥΦΟΣ) |
| `a.b` | a.b and a b and ab and a-b-c | `<mark>a.b</mark>`, `<mark>a b</mark>`, `<mark>a-b</mark>-c`; not `ab` |
| `ada.pem` | ada.pembry ada pem ad.pembry | the first two; not `ad.pembry` |
| `bud budget` (`words`→`[budget]`) | Budget buddy bud | only `Budget` |
| found `[bud, budget]` (Q12 keeps both) | Budget buddy bud | all three; overlaps merge into one mark |
| `bud` | `<b>bud</b> **bud** [bud](http://bud.example.org) &amp;` | `&lt;b&gt;<mark>bud</mark>&lt;/b&gt; **<mark>bud</mark>** …`; `&amp;amp;` shown literally ✓ |
| `bud` | …budget the bud… | `…<mark>budget</mark> the <mark>bud</mark>…` (`…` is a separator) |
| `bud` | …udget review bud | the cut `…udget` is not marked ✓ |
| `予算` / `会議` | 予算会議 🎉 予算 | the whole run `予算会議`, and `予算`; `会議` marks nothing (as the search) |
| `🎉` | party 🎉 time | `words` is `[]`: nothing |
| `strasse`, `ss` | Straße, ßtest | not marked ✓ (index: ß ≠ ss) |
| `fin`, `bud` | ﬁnance, Ｂｕｄｇｅｔ | not marked ✓ (the index doesn't fold ligatures or fullwidth) |
| `NOT bud` | NOT a bud nothing | NOT, bud, nothing (words, not operators) |

`highlight` marks whole tokens. A multi-token word marks its whole phrase, separators included.
That matches "the words a searched word starts".

- **Sentinels.** Use `\x01`/`\x02`. They are separators to unicode61
  (`tokenize("a\x01b") == ["a","b"]`), so replacing any found in the text with a space changes no
  token. Scrub NUL the same way: FTS5's `highlight` drops it (`"x\x00bud"` came back as `x[bud]`).
  Private-use sentinels are wrong, because `Co` is a token character in unicode61.
- **Cost.** 36 µs per string (1,000 calls take 36 ms). With 8 words and a 30-word text, 73 µs. A
  batch of 50 strings (one insert, one select) takes 0.6 ms. A grouped answer is at most 25 titles
  plus excerpts, about 2 ms against R9's 200 ms.
- **Threads.** Reuse `_tokenizer()`'s pattern (`db/search.py:68-74`): one cached in-memory
  connection and a lock. Fall back to the escaped text, unmarked, on `sqlite3.Error`. The MATCH
  string is the one `search_for` already ran (`some`, `_phrase`, `db/search.py:130-141`), so
  anything that fails here failed there first.
- **Where it can differ from the search.** Only where the shown text isn't the stored text. An
  excerpt drops Markdown and collapses whitespace (`plain`, `excerpt`, `db/search.py:353-398`).
  For example, the notes `[bud](http://…/x) rev` have the excerpt `bud rev notes`, and `bud.rev`
  marks `bud rev` there, while the index never saw those two tokens adjacent. That still meets
  R4's wording (the shown word starts with a searched word). No miss was found.
- **(b) Regex over `fold` (`_needles`, `db/search.py:324-329`) fails R4.**
  - It folds more than the index: `σισ`→Σίσυφος, `strasse`→Straße, `ss`→ßtest, `fin`→ﬁnance and
    `bud`→Ｂｕｄｇｅｔ all hit.
  - It keeps only a word's first run, so `a.b` would mark every word starting with `a` (`and`,
    `ab`).
- **(c) Client-side JS** would have to reimplement unicode61's diacritic removal and its
  categories. `String.normalize` plus `\p{M}` folds Greek, as (b) does. The client would also
  need the searched words. **Rejected.**
- **R4's "past what the search reads".** Mark with exactly the `found` list `search_for` searched.
  Today `search_for` computes it internally (`api/search.py:60`) and doesn't return it.
  - **Nothing in this tree caps characters.** `words()` (`db/search.py:99-124`) splits the whole
    query and stops at 8 distinct words. No route cuts `q`. Q12's 1,024-character cap and
    8-token cap are ruled but unbuilt (`spec/search/REVIEW.md` H1/H2).
  - If that remediation puts the cap in `search_for` rather than `words()`, a route that calls
    `index.words(q)` itself would mark words past the cap.
  - So either `search_for` exposes `found`, or the cap must live in `words()`. Add a test: a
    9th token, and a word after character 1,024, are never marked.

## 3. Shape and query length

- **The fragment.** Recommended contents:
  - A root `<div data-palette data-q="…" data-kind="…">`. The `q` attribute is exactly what the
    route read. Jinja escapes it.
  - Grouped: per kind, a `role=group` with its heading and up to 5 `role=option` links. Each
    option has `id="palette-<kind>-<id>"` and a real `href`. A group with `more` ends with a "rest
    of this kind" option carrying `data-kind`.
  - One kind: the page's options, and `data-next="<cursor>"` on the last or root element, absent
    when `next` is null. A cursor is base64url, safe in an attribute.
  - Page size: the plan's call, 20 suggested (≤ 50, Q16). The client never sends `limit`; the
    route fixes it.
  - Keyset pages can repeat a row whose tier changed between pages. The client should skip an
    option whose `id` is already shown.
- **Dropping earlier answers (R5).** With `fetch`, the client knows which request each answer
  belongs to: abort the previous one with an `AbortController` on each change, and check
  `data-q` against the text sent. While a request is pending, the shown list is for earlier
  text, so Enter must do nothing until the answer for the current text lands.
- **Stale cursor (R6).** Send `cursor` only with the `q` and `kind` it came from. The route
  catches `Invalid` (`STALE`, `api/search.py:38, 109-127`) and answers a 400 with no body. The
  client then stops paging silently and never toasts it. This can still happen with a valid
  client, if a person's admin status changes mid-list and the people tiers change.
- **Length (measured).** `cairn serve` runs uvicorn with one worker (`cli/serve.py:39-47`).
  `uv.lock` has no httptools, so it uses h11 0.16.0, whose request head limit is 16 KiB
  (`DEFAULT_MAX_INCOMPLETE_EVENT_SIZE`).
  - The limit only bites when the head arrives in segments, as it does over a real network. A
    17,000-character `q` sent in 1,400-byte pieces answered **400 "Invalid HTTP request
    received."** from uvicorn, not the app, then reset the connection. 16,000 answered 200.
  - Sent in one write on loopback, 20 KB and 100 KB both answered 200. Loopback hides the limit.
  - Cloudflare is the documented proxy (`docs/deploy.md` § 3). Its own URL and header limits
    were not checked here.
  - **Recommendation: GET, with the client sending the first 1,024 code points**
    (`Array.from(text).slice(0, 1024).join("")`). Python's characters are code points, so the
    answer is identical by Q12, and R5's "no error" holds.
  - Worst case percent-encoded: 12 bytes per code point for 4-byte characters, about 12.3 KB.
    1,024 CJK characters measured at 9,216 bytes and answered 200. That stays under 16 KiB with
    the cookies.
  - `URLSearchParams` encodes `+` and space correctly. Litestar decodes `+` as a space (checked).
  - A lone surrogate from a paste makes `encodeURIComponent` throw. Call `toWellFormed()` first.
  - POST would buy nothing more and would cost CSRF plus a place in the `ALLOWED` list.
  - Optionally answer `Cache-Control: no-store`. Nothing caches it today.

## 4. R14 — telling an answer from a failure

How each failure looks to `fetch`:

| Failure | What `fetch` sees |
|---|---|
| Offline / unreachable | Rejects with a `TypeError`. The service worker leaves the request alone. |
| Server error | `!res.ok`, status 5xx; the body is not the fragment. |
| Session ended, plain fetch | **Follows the 302** and resolves 200 with the **login page's HTML** (`res.redirected`, URL `/login…`). This is the trap. |
| Session ended, with `HX-Request: true` | 401 with `HX-Redirect`; `fetch` ignores the header. |
| Request head too long | 400 text from uvicorn (prevented by the 1,024 cut). |

**Recommendation:**

- **Use `fetch`, not htmx, for the palette.** htmx 2.0.11 acts on `HX-Redirect` before it looks
  at the status, so an htmx request would navigate to `/login` and lose the box's text, against
  R14. htmx would also toast the route's 400s (`cairn.js:265`).
- Send `HX-Request: true`, so a sign-out is a 401 rather than a followed redirect.
- Also pass `redirect: "manual"` as a guard. Any redirect then becomes an `opaqueredirect`,
  status 0.
- Accept an answer only if all three hold: `res.ok`, `res.status === 200`, and the parsed root
  is `[data-palette]`.
- Treat anything else (a rejection, 4xx, 5xx, 0, or a missing marker) as R14's line: keep the
  text, and try again on the next change.
- A 401 could also show "signed out" and link to `/login?next=<here>`. R14 asks only for "isn't
  available".
