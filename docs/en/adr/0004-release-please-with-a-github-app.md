# ADR 0004 – Releases with release-please and a dedicated GitHub App

- Status: accepted (2026-12)
- Context: versions and the CHANGELOG must follow Conventional Commits (SemVer) without
  manual steps; PyPI publishing runs `publish.yml` when a GitHub release is published.
  Pull requests and releases created with the workflow `GITHUB_TOKEN` start no other
  workflow, and the conventions forbid the user's own account for the release bot.
- Decision: `release-please.yml` runs release-please (manifest mode, `python` release
  type, tags `vX.Y.Z`, `uv.lock` updated as an extra TOML file) with a token from a
  dedicated GitHub App (`RELEASE_APP_CLIENT_ID` variable, `RELEASE_APP_PRIVATE_KEY`
  secret). Merging its release PR creates the release, which runs `publish.yml`.
- Consequences: the release PR gets CI like any PR; the App needs contents, pull
  requests and issues (labels `autorelease: *`) write access on this repository only;
  until the App exists the workflow fails without effect.
- Rejected: `GITHUB_TOKEN` (no CI on the release PR, no publish run, and it needs
  "Allow GitHub Actions to create pull requests"); a personal access token (tied to the
  user's account); manual releases (version and CHANGELOG drift).
