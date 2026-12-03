# Contributing

1. `uv sync`, then `uv run pre-commit install`.
2. Branch from `main` as `<type>/<short-description>`; Conventional Commits
   (`feat:`, `fix:`, `docs:`…): release-please derives the next version and the
   CHANGELOG from them.
3. Business rules go in pure modules (`parser`, `validation`, `fires`…) with unit tests;
   `tools/` stays a thin MCP layer.
4. Before opening a PR: `uv run poe check` (same checks as CI).
5. Update `README.md` and its French mirror `README.fr.md` in the same PR.

To refresh the namelist reference for a new FDS release, see
`scripts/extract_namelists.py`.
