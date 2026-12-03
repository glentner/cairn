# Research 05 — compressing the answers (GOAL Q5)

Targeted reads, done by the planner at the plan sign-off: the maintainer took R7's cost with
compression, and the change sits in `src/cairn/web/__init__.py`, a high-blast-radius path, so its
contract is pinned here before design (trigger 2). Litestar 2.25.0, as locked.

## What Litestar offers

- `Litestar(compression_config=CompressionConfig(backend="gzip", …))` adds
  `CompressionMiddleware` to every HTTP route of the app. Fields used here: `minimum_size`
  (default 500 bytes), `gzip_compress_level` (default 9), `exclude` (path regexes, the same
  pattern form `CSRFConfig.exclude` takes in `create_app`).
- It compresses only when the request's `Accept-Encoding` names the backend, sets
  `Content-Encoding` and adds `Vary: Accept-Encoding`. A single-body answer under `minimum_size`
  goes out as is.
- **Streamed answers are compressed too** (`more_body` chunks, middleware l. 143–150), so a
  `Stream` is affected unless its path is excluded.

## What must be left alone

| Path | Why | Pattern |
|---|---|---|
| `/a/<id>/file` | an attachment's bytes, a `Stream` (`routes/attachments.py` → `file_response`), often already compressed (images, PDF); § Invariants 6 serves them with `nosniff` and the detected type | `^/a/\d+/file$` |
| `/api/v1/attachments/<id>/file` | the same bytes through the API (`api/attachments.py` → `download`) | `^/api/v1/attachments/\d+/file$` |
| `/mcp` | FastMCP's streamable-HTTP app mounted at `/mcp` (`mcp.endpoint`); its answers stay as FastMCP sends them | `^/mcp` (as `mcp.EXCLUDE`'s path) |

Backups have no download route (they stay on the server), and nothing in the app answers with
server-sent events. The static files router (CSS, JS, fonts) is compressed with everything else,
which the service worker caches transparently (it stores the decoded response).

## Level and cost

At R7's workload the answer is ~750 KB; `gzip -6` takes it to ~31 KB ([04-cost](04-cost.md)).
Level 9, Litestar's default, costs more CPU for a few percent less; level 6 is the usual balance
and is set explicitly. The P4 bench prints the server time and size with and without
`Accept-Encoding: gzip`, so the PR states both.

## Tests

- httpx's `TestClient` sends `Accept-Encoding: gzip, deflate` by default and decodes the answer,
  so the existing suite reads decoded bodies unchanged.
- The smallest pin: an htmx GET of a list (well over 500 bytes) with `Accept-Encoding: gzip`
  answers `Content-Encoding: gzip` and `Vary: Accept-Encoding`, and the decoded body is the same
  as without it; an attachment's `/a/<id>/file` and a request to `/mcp` carry no
  `Content-Encoding`. One test file, `tests/test_compression.py`, about 30 lines.

## Implications for PLAN

About 8 production lines in `create_app` (the import, the config, the three excludes), in P4
beside the measurement it changes; `docs/deploy.md` says the app compresses its pages itself.
