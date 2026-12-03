# 00 — Digest

- **The settings** are `site.name` and `site.colour` in `cairn.config.DEFAULTS`, so the
  environment and `cairn.toml` both set them. The colour is checked in `Settings.build`, which
  raises `ConfigError` (exit 2, `cairn: …`) before anything binds; it imports `COLOURS` inside
  the check, since a top-level import cycles through `cairn.web` ([01](01-app-factory.md)).
- **The name** replaces the literal "Cairn" where the app names itself: the manifest, the Apple
  title, every `<title>`, the top bar's and `nameView()`'s suffix strip, and the sidebar's
  wordmark. The unset site renders byte-for-byte as today, so the goldens stand.
- **The icons** are today's files recoloured, one directory per colour under `static/icons/`,
  drawn by a committed script with Pillow as its only (inline) dependency, never a runtime one
  ([02](02-icon-variants.md)): 573,024 bytes for all twelve.
- **Where the icons are** becomes one value per app, `/static/icons/` or
  `/static/icons/<colour>/`, read by `head_meta.html`, the manifest and the worker's shell.
