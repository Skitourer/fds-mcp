# Contributing

1. `uv sync`, then `uv run pre-commit install`.
2. Branch from `main` as `<type>/<short-description>`; Conventional Commits
   (`feat:`, `fix:`, `docs:`…): release-please derives the next version and the
   CHANGELOG from them.
3. Business rules go in pure modules (`parser`, `validation`, `fires`…) with unit tests;
   `tools/` stays a thin MCP layer.
4. Before opening a PR: `uv run poe check` (same checks as CI).
5. Update the documentation in the same PR: `docs/en/` is the source, `docs/fr/` its
   French mirror (same files and headings); `README.md` / `README.fr.md` stay short.
   `uv run poe docs` builds the site strictly (as CI does), `uv run poe docs-serve`
   previews it. The full guide is the
   [Contributing page](https://skitourer.github.io/fds-mcp-server/contributing/).

To refresh the namelist reference for a new FDS release, see
`scripts/extract_namelists.py`.
