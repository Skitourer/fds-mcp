# Contributing

```bash
git clone https://github.com/Skitourer/fds-mcp-server.git && cd fds-mcp-server
uv sync
uv run pre-commit install
uv run poe check     # ruff, format, pyright strict, pytest + coverage (same as CI)
uv run poe docs      # build this site (English and French) in strict mode
```

- Branch from `main` as `<type>/<short-description>`; Conventional Commits (`feat:`,
  `fix:`, `docs:`…): release-please derives the next version and the CHANGELOG from
  them ([ADR 0004](adr/0004-release-please-with-a-github-app.md)).
- Business rules go in pure modules (`parser`, `validation`, `fires`…) with unit tests;
  `tools/` stays a thin MCP layer.
- Documentation is updated in the same PR as the code: English pages in `docs/en/`, the
  French mirror in `docs/fr/` with the same files and headings
  ([ADR 0009](adr/0009-zensical-one-build-per-language.md)).
- Tests that run a real FDS (`fds` marker) are skipped unless FDS is found
  (`FDS_EXECUTABLE` or `fds` on the PATH): `uv run pytest -m fds`. They fail at once if
  that FDS cannot start; on Windows, run them from a shell where `fds` works (after
  `fdsinit`). In CI they run in the
  `FDS (Linux)` job, inside the `openbcl/fds` Docker image
  ([ADR 0005](adr/0005-real-fds-in-ci-with-docker.md)).
- Remote run tests (`slurm` marker) need a Slurm cluster reached over SSH, set with
  the `FDS_MCP_REMOTE_*` variables; they are skipped otherwise. In CI the
  `Remote runs (Slurm)` job starts the single-node cluster of `ci/slurm`
  ([ADR 0027](adr/0027-remote-runs-against-a-slurm-container.md)).
- Test data come from the FDS verification and validation cases (NIST, public domain);
  see `tests/data/README.md`.
- New FDS release: `uv run python scripts/extract_namelists.py <fds>/Source FDS-x.y.z`.
- Release: merging the release PR kept by release-please creates the GitHub release,
  which publishes to PyPI (trusted publishing).
- Agent conventions: `AGENTS.md` at the root of the repository.
