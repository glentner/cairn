# 01 — The app factory and the places a site's identity reaches

Read on `eaa04c8`, because the change touches `src/cairn/web/__init__.py`, which § Invariants
lists as high blast radius (§ 4, auth). Done by the planner, not a fan-out: the appetite is small
and the questions are a handful of reads.

## `src/cairn/web/__init__.py`

- `create_app(config)` already holds the `Settings` it serves with. `configure_jinja` puts
  `version`, `assets`, `development`, `can_edit` and `max_upload` into the Jinja globals; two more
  (the site's name and where its icons are) go in the same `env.globals.update(…)`. Nothing else
  in the file changes: auth (`build_auth`), CSRF (`exclude=[…]`), the session hook and the
  exception handlers are untouched.
- `/static` is one `create_static_files_router(path="/static", directories=[HERE / "static"])`.
  It serves nested paths, so `static/icons/<colour>/…` needs no new route, and it is public today
  (the sign-in page loads the icons), so a colour's icons are public the same way.
- `config` is a dependency (`Provide(lambda: config)`), so `routes/system.py`'s manifest and
  service worker can take it as a parameter like any handler.

## Where "Cairn" and the icons are written today

- **Name:** `routes/system.py` `MANIFEST` (`name`, `short_name`); `components/head_meta.html`
  (`apple-mobile-web-app-title`); `base.html` and `layouts/fragment.html` (`<title>` default);
  seventeen page templates' `{% block title %}… · Cairn{% endblock %}` and `offline.html`'s
  title; `layouts/app.html`'s top bar, which strips `" · Cairn"` from `self.title()`;
  `static/js/cairn.js` `nameView()`, which strips `/ · Cairn$/` from `document.title` after each
  swap; `components/sidebar.html`'s wordmark (`cairn`, lowercase, in the brand font) and its
  `aria-label`.
- **Icons:** `assets.ICONS` (six URLs under `/static/icons/`), folded into `assets.SHELL`, which
  `/sw.js` precaches; `head_meta.html`'s three `<link>`s; `MANIFEST["icons"]` (three).
  `favicon-32.png` is served but referenced by no page (only `tests/test_polish.py` checks it).
- `tests/golden/rows/*` hold full pages: their `<title>`, top bar and head are the unset site's,
  so a design that renders the unset site byte-for-byte as today leaves them alone.

## `cairn.config`

- `CAIRN_SITE_NAME` and `CAIRN_SITE_COLOUR` reach `config.site.name` and `config.site.colour`
  once `DEFAULTS` has a `site` table (probed: cmdkit nests on the underscore, as the module's
  docstring says). `cairn.toml`'s `[site]` works the same way.
- A `ConfigError` raised in `Settings.build` is printed by `cairn.cli.report_config_error` as
  `cairn: <message>` with exit status 2, before `cairn serve` imports uvicorn.
- `COLOURS` lives in `cairn.web.filters`. `cairn.web/__init__.py` imports `cairn.config` at
  package import, so a top-level `from cairn.web.filters import COLOURS` in `cairn.config`
  cycles (`Settings` isn't defined yet when the web package asks for it).
