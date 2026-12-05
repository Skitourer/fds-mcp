# Agent instructions

Single source of truth for every coding agent (Claude Code, Codex, Copilot…); `CLAUDE.md`
only contains `@AGENTS.md`. Copied from the `skitourer/agent-conventions` template; the
last two sections are specific to fds-mcp. Written in English to save tokens; talk to the
user in French.

## 1. Language

- Code, comments, docstrings, file names, commits, PRs/MRs, issues: English.
- Docs are bilingual: English is the source, French a mirror translation updated in the
  same PR (same structure and headings).
- Chat with the user: French, concise, conclusion first, no recap of what is already
  known; explain the technical "why" only when it helps a decision.
- Each project keeps a glossary (Project specifics); use its terms everywhere, no synonyms.
- User-facing app texts are never hard-coded: they live in translation resources, using
  the stack's standard i18n mechanism (chosen with an ADR), so a new language needs no
  code change.

## 2. Code conventions

Tools enforce style; this file only holds what tools cannot check. Every repo has
`.editorconfig`, pre-commit hooks, and CI running the same checks.

| Language | Format | Analysis | Tests | Notes |
|---|---|---|---|---|
| Python | ruff format | ruff, pyright strict | pytest | type hints everywhere; uv only (no pip, no global env) |
| TypeScript / Svelte | prettier | TS `strict`, svelte-check | vitest | no ESLint unless needed |
| JavaScript (no build) | prettier | `tsc` `checkJs` + `strict`, types in JSDoc | vitest | ES modules served as is; `@types/*` for libraries |
| C / C++ | clang-format | clang-tidy; `-Wall -Wextra` as errors in CI | GoogleTest + CTest | CMake; sanitizers (address, undefined) in tests |
| Shell | shfmt | shellcheck | bats | `#!/usr/bin/env bash`, `set -euo pipefail`; beyond ~100 lines, use Python |
| PHP | PHP-CS-Fixer (PER-CS) | PHPStan | PHPUnit | `declare(strict_types=1);`, Composer |
| End-to-end | | | Playwright | |

**Unlisted language**: before writing the first file, propose the community-standard
formatter, linter, dependency manager and test framework; once approved, add a row here
(in the project and in this template).

- Readable without context: explicit names, no abbreviations except universal ones
  (`id`, `url`).
- Small single-purpose functions; ~40 lines is a cue to split, not a hard limit.
- Comments explain **why** (business rule, source, workaround), never what. Numeric rules
  cite their source.
- Docstring for modules and public functions (one sentence is enough).
- No dead or commented-out code: git remembers.
- Business logic is pure (no DB, network or files) in its own module; it gets the most
  tests.
- Configuration through environment variables (12-factor), each documented in
  `.env.example`.
- Simple first: no abstraction before two real uses. Every new dependency is justified
  (maintenance, licence, weight); prefer the standard library.
- Fail early: validate inputs at boundaries; never swallow errors (no bare `except`).

## 3. Repository

Rules apply to GitHub and GitLab ("PR" also means MR).

- GitHub Flow: `main` is always releasable and protected. Short branches named
  `<type>/<short-description>`. One PR = one topic; it references its issue
  (`Closes #12`) and states why, what was verified, and what a human must test.
- Squash merge; the PR title becomes the commit message.
- Conventional Commits: `feat`, `fix`, `docs`, `refactor`, `test`, `perf`, `ci`, `build`,
  `chore`; `!` or `BREAKING CHANGE:` for breaking changes.
- Issues: clear title and acceptance criteria. Use existing labels; never create labels
  without approval.
- Standard files: README, LICENSE, CONTRIBUTING, SECURITY, CHANGELOG (generated),
  `.gitignore`, `.editorconfig`, `.gitattributes`, `.env.example`, short issue and PR/MR
  templates.
- Licence: always ask the user, never pick a default.
- Never commit secrets, `.env` files or personal data.

| | GitHub | GitLab |
|---|---|---|
| CI | Actions | GitLab CI |
| Dependency updates | Dependabot | Renovate |
| Releases and CHANGELOG | release-please | semantic-release or release-please CLI |
| Static security analysis | CodeQL | SAST template (Semgrep) |

### Repository settings

Propose them when a repository is created, apply them once approved:

- Squash merge only, PR title as message; delete branch after merge.
- Protected `main`: required CI checks, linear history, no force push, no deletion.
- Secret scanning and push protection; dependency alerts and security updates;
  CodeQL (GitHub) or SAST (GitLab).
- Private vulnerability reporting on (SECURITY.md points to it).
- CI tokens read-only by default; CI cannot approve PRs.
- Unused features off (wiki, projects…).
- GitLab: protected branches, "Pipelines must succeed", squash required, delete source
  branch.

## 4. Confidentiality

- Before the first commit of a repo, **ask whether it is personal or professional**.
  Never infer it from the folder or the forge.
- Personal: repo-local git identity, never the global one:
  `git config user.name "Skitourer"` and
  `git config user.email "149181038+Skitourer@users.noreply.github.com"`; check with
  `git config --show-origin user.email`.
- Professional: keep the machine's professional identity.
- Personal projects: no professional login, email or machine name in commits, PRs,
  issues, code, docs, screenshots or published logs. No absolute local paths
  (`C:\Users\…`) in committed files, ever.
- Tests, examples and docs use fictitious data only.
- Secrets live only in `.env` (git-ignored) and forge secrets; never printed in logs or CI.
- Secret detection in every repo: gitleaks as a pre-commit hook and in CI (full history,
  `fetch-depth: 0`); on GitHub also secret scanning and push protection.
- A committed secret is revoked immediately; rewriting history is not enough.
- No professional code or data in personal projects, and vice versa. No project data sent
  to external services (online converters, pastebins, third-party APIs) without approval.
- Professional restrictions: none yet. List here the repos, code or data agents must not
  process.
- AI use: agent commits keep the `Co-Authored-By: Claude …` trailer; the README states
  the project is developed with Claude's help.

## 5. Security

Based on OWASP Top 10 and ASVS level 1; applies to anything reachable over a network.

- Inputs: validated at boundaries with schemas (pydantic, zod…); parameterised queries or
  ORM; never build shell commands from user data.
- Outputs: rely on framework escaping (no `{@html}` or `innerHTML` with user data); errors
  returned to clients carry no stack trace or internals.
- Accounts: argon2 or scrypt hashing; rate-limited login; cookies `HttpOnly`, `Secure`,
  `SameSite`; CSRF protection; authorisation checked server-side on every route, never
  only in the UI.
- **Two-factor authentication: whenever a project manages accounts, ask the user whether
  to support 2FA (TOTP, passkeys). The user decides.**
- Web: HTTPS only; security headers (CSP, HSTS, `X-Content-Type-Options`,
  `frame-ancestors`); restrictive CORS; request and upload size limits.
- Least privilege: containers run as non-root on minimal images; CI tokens read-only by
  default; service accounts narrowly scoped.
- Logs: no passwords, tokens or personal data.
- CI: dependency audit (pip-audit, npm audit) and static security analysis (ruff `S`
  rules, CodeQL or Semgrep).
- C / C++: sanitizers in tests; no unbounded functions (`strcpy`, `sprintf`, `gets`).
- Before releasing a network-facing feature, the agent runs a security review of the diff.

## 6. Quality and tests

- New or changed business rule → unit tests. Bug fix → first a failing test that
  reproduces it.
- API or CLI → integration tests (temporary database, no network).
- End-to-end tests (Playwright) only for apps whose UI is used by others than the
  developer: a few critical paths.
- Tests are fast (under a minute in total) and deterministic: no network, fixed dates and
  seeds, fictitious data.
- Coverage is a CI floor (**80 % by default**), not a goal.
- Before saying "done": run the same checks as CI and report real results, failures
  included; check UI changes in a real browser (screenshot); review the own diff; the PR
  lists what a human must test.
- Automated dependency updates, grouped weekly; security alerts and fixes on.

## 7. Documentation

- Updated in the same PR as the code it describes.
- Light Diátaxis: Guide (install, use) · Technical (architecture, algorithms, API, data) ·
  Operations (deploy, backup, upgrade) · Contributing · Decisions (ADR).
- The agent writes an ADR for every structural choice (major dependency, architecture,
  data format): context, decision, consequences, rejected alternatives, ~10 lines.
- Diagrams in Mermaid. API references are generated (OpenAPI, docstrings), never copied
  by hand; for a new project, ask whether to generate one from docstrings (mkdocstrings).
- MkDocs Material for all docs, on GitHub and GitLab alike (no forge wiki); strict build
  in CI, published on GitHub or GitLab Pages. Bilingual with mkdocs-static-i18n
  (`page.md` English, `page.fr.md` mirror). C / C++: Doxygen for the API reference.
- README: what and for whom, a screenshot, quick start in ≤ 5 commands, links to the
  docs, licence, "developed with the help of Claude".

## 8. Environment

- Windows 11 with Git Bash and PowerShell. Documented commands work on Windows and Linux;
  tooling in Python rather than shell beyond a few lines.
- `.gitattributes` with `* text=auto eol=lf`. Pinned tool versions (`.python-version`,
  `engines` in `package.json`, compiler in CMake).
- Task runners: poe (Python), npm scripts, CMake presets. No Makefile.
- Docker and dev containers are optional.
- At the end of each coding session, restart the app's local servers and give the URLs.
  Check that a port is free first; never kill a process the agent did not start.
- Scratch files, one-off scripts, screenshots and downloads go to the session's temporary
  directory, never into the repo.

### Ask at the start of a new project

Personal or professional · Linux environments to use (access, what is allowed) ·
professional network (proxy, corporate certificates, internal mirrors) · licence ·
generated API reference · deliverables · 2FA if there are accounts · repository settings.
Record the answers in Project specifics.

## 9. Agent autonomy

**Without asking**: read, search, run tests, linters and local servers; edit code on a
work branch and commit locally; install already-declared dependencies (`uv sync`,
`npm ci`).

**Propose, then wait for approval.** The user will not think to ask: the agent proposes
at the right time ("the branch is ready, shall I push and open the PR?"), then acts once
approved. An approval covers the proposed action only.

- Push a branch, open a PR or MR; merge it.
- Create an issue.
- Add, remove or major-upgrade a dependency.
- Make a structural choice (with an ADR).
- Change CI, workflows or quality tools.
- Delete files or data the agent did not create.
- Extend the scope: extra ideas are proposed separately, never slipped into the PR.
- Sensitive actions, proposed with their consequences and what is irreversible: release,
  tag, direct push to `main`, force push, history rewrite, deleting remote branches, repo
  settings, branch protection, secrets, production or remote servers, writing outside the
  project repo (other repos, external issues, online services).

**Way of working**

- For a decision that belongs to the user, give an argued recommendation, not a neutral
  list of options.
- When blocked (permission denied, missing tool), explain and ask; never work around it.
- End of session: what was done, what was verified, what remains to test or decide.

**Token economy, without losing quality**

- Instruction files stay short and factual; nothing a tool already enforces.
- Read targeted excerpts (search, line ranges) rather than whole files; do not re-read a
  file just edited.
- Filter long outputs (logs, CI) before reading them.
- Subagents only for truly parallel or large work.
- Do not repeat what is already established in the conversation.
- Never cut verification (tests, CI, screenshots) to save tokens.

## 10. Releases and deployment

- SemVer derived from Conventional Commits (`fix` → patch, `feat` → minor, breaking →
  major). release-please (GitHub) or semantic-release (GitLab) maintains a release PR and
  the CHANGELOG; merging it publishes the release.
- The release bot uses a dedicated identity (GitHub App, GitLab project token), never the
  user's account.
- Deliverables: an app is a Docker image on the forge registry, tagged with the version
  and `latest`, multi-arch if needed; a library goes to PyPI or npm (or an internal
  mirror); anything else is defined with the user.
- Deployment documented step by step: install, upgrade, backup, restore, rollback.
  Configuration through environment variables, one `.env` per environment, never
  versioned. Automated backups; restore tested at least once. Internet exposure only
  behind HTTPS.

## Project exceptions

- **Tool output language**: MCP tool results (messages, summaries) are in English and are
  not translated resources (§1): their reader is an LLM client, which answers the user in
  the user's language. No i18n layer is needed.
- **Documentation site**: Zensical (MkDocs successor, same Material look) replaces MkDocs
  Material (§7), with one build per language instead of mkdocs-static-i18n:
  `docs/en/` is the source, `docs/fr/` the mirror with the same file names (ADR 0009).
  Published on GitHub Pages by `.github/workflows/docs.yml`. No generated API reference.

## Project specifics

### Overview

MCP server (Python, `MCPServer` from the official `mcp` SDK 2.x, ADR 0008) for Fire Dynamics Simulator
(FDS, NIST), usable from **any MCP client** (Claude, Copilot/VS Code, Cursor, ChatGPT,
Gemini CLI, local models). It validates and summarises `.fds` input files, reads
`_hrr.csv` / `_devc.csv` results and slice files, serves an FDS modelling guide, and runs
FDS (`fds_run_simulation`, `fds_get_status`, `fds_stop_simulation`, ADR 0007). FDS is not
installed in cloud sessions: tests that run it (`fds` marker) use the `openbcl/fds`
Docker image in CI (ADR 0005); in a cloud session, start `dockerd` to use the same
image.
PyPI distribution: `fds-mcp-server` (`fds-mcp` is taken); commands `fds-mcp-server` and
`fds-mcp`.

Client-neutral rules (ADR 0003), for every new tool:

- a tool, never only a resource or prompt; name prefixed `fds_`; few tools;
- simple typed parameters, `Literal` enums instead of free text;
- self-contained description (Google-style docstring, dedented by `tools/common.tool`)
  that names no particular client;
- errors raised as `ToolError` that say what to do next; compact structured output with
  bounded lists;
- paths go through `PathPolicy` (workspace confinement); no tool accepts a command line.

### Commands

```bash
uv sync                      # install (dev group included)
uv run fds-mcp               # stdio server
FDS_MCP_TOKEN=... uv run fds-mcp --http --workspace DIR   # HTTP server on 127.0.0.1:8000/mcp
uv run mcp dev src/fds_mcp/server.py   # MCP Inspector on the working copy
uv run poe check             # lint + format check + pyright + tests (same as CI)
uv run pytest -m fds         # tests that run a real FDS (FDS_EXECUTABLE or fds on PATH)
uv run pytest -m slurm       # remote runs on a Slurm cluster (FDS_MCP_REMOTE_*, ci/slurm)
uv run poe format            # format
uv build                     # wheel + sdist (published by .github/workflows/publish.yml)
uv run python scripts/extract_namelists.py <fds>/Source FDS-x.y.z   # refresh reference
uv run poe docs              # strict docs build, EN then FR, into site/ (same as CI)
uv run poe docs-serve        # live preview of the English docs
```

### Layout

```
src/fds_mcp/
  parser.py      namelist records -> NamelistRecord(group, params, line)
  reference.py   known groups/parameters (data/namelists.json, from FDS Source/*.f90)
  geometry.py    meshes, MULT expansion, boxes
  fires.py       burning surfaces, HRR estimate, D*/dx
  validation.py  fds_validate_input checks (pure)
  summary.py     fds_summarize_input (pure)
  results.py     FDS CSV reader (fds_read_results)
  hrrcheck.py    obtained HRR against the prescribed HRR (hrr_check)
  comparison.py  one column of several runs aligned (fds_compare_results)
  slices.py      CHID.smv index and .sf slice reader (fds_read_slice)
  plots.py       PNG charts: curves over time, plane slice maps (fds_plot_results,
                 fds_plot_slice)
  tenability.py  tenability criteria, FED/FEC, ASET (fds_check_tenability)
  effects.py     thermal and toxic effect distances (fds_effect_distances)
  report.py      study report: Markdown and charts of 1 to 4 runs (fds_write_report)
  outfile.py     CHID.out parser (for fds_get_status)
  steps.py       speed and remaining time from CHID_steps.csv (fds_get_status)
  runner.py      launch checks (pure) and JobManager (FDS processes, queue, CHID.log,
                 CHID.stop)
  remote.py      remote target settings, job script, scheduler commands (pure)
  remoterunner.py submit, follow, stop remote runs over ssh/scp (ADR 0020)
  inputedit.py   set/remove one parameter of an input file (restart, fds_edit_input)
  files.py       list a folder, read and write .fds files (clients without files)
  casebuilder.py room fire input file from a structured description (fds_build_case)
  outdoor.py     open-air domain, &WIND, domain size check (fds_build_case, ADR 0023)
  protection.py  smoke detectors, sprinklers, mechanical vents (fds_build_case)
  carpark.py     fire spread between vehicles, jet fans (fds_build_case)
  vehicles.py    vehicle design fire curve and battery HF, cited sources (ADR 0021)
  variants.py    variant of an input file: CHID, changes, mesh refinement
                 (fds_create_variant)
  guide.py       fds_get_guide topics (data/guide/*.md)
  config.py      Settings (workspace)
  http.py        streamable HTTP app behind the bearer-token middleware
  tools/         MCP layer: common.py (registration), paths.py (workspace), one module
                 per tool family
  server.py      CLI (stdio default, --http), build_server()
tests/data/      FDS Verification/Validation inputs, real CSV outputs, synthetic .out
docs/en/         documentation source (Zensical, zensical.toml), ADRs in docs/en/adr/
docs/fr/         French mirror (zensical.fr.toml, built into site/fr/)
scripts/         build_docs.py (both languages), extract_namelists.py
```

Business logic stays out of `tools/`; tools only check paths and turn exceptions into
`ToolError`. Tests call tools in process through `MCPServer.call_tool`; the HTTP app is
tested through `httpx2.ASGITransport`.

### Glossary

| Term | Meaning |
|---|---|
| record | one namelist entry `&GROUP ... /` in a `.fds` file |
| group | namelist name (`MESH`, `OBST`, …) |
| parameter | `NAME=value` inside a record; indexed forms like `MATL_ID(1,1)` |
| CHID | case identifier (`&HEAD CHID`), prefix of every output file |
| HRR / HRRPUA | heat release rate (kW) / per unit area (kW/m²) |
| D* | characteristic fire diameter; D*/dx is the mesh-resolution indicator |
| domain | union of all meshes after `MULT` expansion |
| issue | one validation finding: level `error` / `warning` / `info`, code, line |
| workspace | folder outside which tools refuse every path (mandatory for HTTP) |
| token | `FDS_MCP_TOKEN`, bearer token required by the HTTP transport |

### Start-of-project answers

- Personal project (repo-local identity Skitourer / noreply email). Licence: MIT.
- Environments: cloud sessions (Linux, no FDS) for everything that does not run FDS;
  the user's Windows 11 PC (VS Code) for FDS runs.
- FDS reference version: FDS-6.11.2 (namelists extracted from its `Source/`).
- Deliverable: PyPI package `fds-mcp-server`, run with `uvx fds-mcp-server`, published
  by a GitHub release (trusted publishing) that release-please creates with a dedicated
  GitHub App (ADR 0004).
- Repository settings (applied 2026-12): squash merge only (PR title, commit details
  kept), head branches deleted after merge; ruleset `main` without bypass (no deletion,
  no force push, linear history, PR with squash only, the 5 CI checks required); secret
  scanning and push protection, Dependabot alerts and security updates, CodeQL default
  setup, private vulnerability reporting; read-only workflow token, Actions cannot
  create or approve PRs; wiki and projects off. Environment `pypi` for PyPI publishing.
- Not decided yet: professional network constraints, generated API reference.
  2FA: not applicable (no accounts; HTTP uses a static token).
