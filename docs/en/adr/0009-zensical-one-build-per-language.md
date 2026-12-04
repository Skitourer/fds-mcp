# ADR 0009 – Documentation site with Zensical, one build per language

- Status: accepted (2026-12)
- Context: the conventions ask for a bilingual MkDocs Material site with
  mkdocs-static-i18n. Material for MkDocs is in maintenance mode (fixes until
  2027-05); its successor Zensical, by the same team, does not support multilingual
  sites or mkdocs-static-i18n yet (internationalisation is on its backlog).
- Decision: Zensical (dev dependency), one site per language: `docs/en/` (source) and
  `docs/fr/` (mirror, same files and headings), `zensical.toml` and `zensical.fr.toml`,
  built by `scripts/build_docs.py` (`uv run poe docs`, strict) to `site/` and
  `site/fr/`, linked by the theme's language selector (`extra.alternate`). CI builds
  the site on every PR; `.github/workflows/docs.yml` publishes it to GitHub Pages from
  `main`. The README becomes a short entry page; ADRs live in `docs/<lang>/adr/`.
- Consequences: two configuration files to keep in step (navigation titles differ); a
  page missing in one language is a broken link caught by the strict build only when
  something links to it. No generated API reference: the tools are the API and are
  described in the guide.
- Rejected: Material for MkDocs with mkdocs-static-i18n (end of maintenance in 2027);
  the third-party zensical-i18n wrapper (young, one more dependency for a ~30-line
  script); waiting for Zensical's own i18n (no date).
