# fds-mcp

**English** · [Français](README.fr.md)

[MCP](https://modelcontextprotocol.io) server for
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). Any MCP
client — Claude, GitHub Copilot in VS Code, Cursor, Gemini CLI, ChatGPT, local models —
can **check an `.fds` file before spending hours of CPU on it**, **summarise the case**,
**run FDS and follow the run**, **read the results** (`_hrr.csv`, `_devc.csv`, slices)
and get **FDS modelling help**. Intended
for fire safety engineers and researchers who use FDS.

> Status: alpha.

## Tools

Everything is exposed as tools (no client needs resources or prompts); names start with
`fds_`, choices are enums.

| Tool | Purpose |
|---|---|
| `fds_validate_input(path, min_level)` | Checks an `.fds` file: unknown groups/parameters (reference extracted from the FDS 6.11.2 source), `&HEAD`, `&TIME`/`T_END`, `&MESH`, OBST/VENT/DEVC inside the meshes (`MULT` expanded), undefined `SURF_ID`/`MATL_ID`/`PROP_ID`/`CTRL_ID`/`DEVC_ID`/`PART_ID`/`RAMP` references, duplicate IDs, D*/dx of each fire, cells unevenly spread across MPI processes (`MESH`/`MPI_PROCESS`). Issues have a level (`error`, `warning`, `info`), a code and a line; `min_level` filters them. |
| `fds_summarize_input(path)` | Meshes, cells, cell sizes, duration, fires (HRRPUA × area → HRR), devices by `QUANTITY`, requested outputs. |
| `fds_read_results(directory, chid, file, column, t_start, t_end, …)` | `file` = `all`/`hrr`/`devc`: columns, units, min/max/time of max/final value, bounded preview; with `column`, one series over a time window, downsampled. |
| `fds_read_slice(directory, chid, slice_number, t_start, t_end, max_times)` | Without `slice_number`: the structured slices (`&SLCF`) of the case, numbered, with quantity, unit and plane (`y = 0.4 m`). With a number: minimum, maximum and mean of that plane over every mesh at each output time (bounded), overall extremes with time and location. Reads `CHID.smv` and `CHID_*.sf` directly. |
| `fds_get_guide(topic)` | `topic` = `workflow`, `mesh_resolution` (D*/dx, cell size table), `best_practices`, `common_errors`, `outputs`. Also published as resources `fds://guide/{topic}` for clients that use them. |
| `fds_run_simulation(path, mpi_processes, openmp_threads)` | Validates the file (refused if it has errors), then starts FDS in the background in the file's folder and returns a `job_id` (the input path). The program is the one configured on the server (`FDS_EXECUTABLE`, `FDS_MPIEXEC`); process counts are checked against the meshes (`MPI_PROCESS`) and CPUs; at most `FDS_MCP_MAX_JOBS` runs at once. Console output goes to `CHID.log`. |
| `fds_get_status(job_id)` | `running`, `completed`, `stopped by user`, `failed` or `not started`; simulated time, progress, time step, CFL, `ERROR`/`WARNING` lines from `CHID.out` and `CHID.log`. Also follows runs started outside the server. |
| `fds_stop_simulation(job_id)` | Creates `CHID.stop`: FDS ends cleanly at the next time step and writes a restart file. |

Example `fds_validate_input` summary:

```text
simple_test.fds: OK - 0 error(s), 0 warning(s), 1 info(s)
[info] line 9 &SURF: fire SURF 'BURNER': HRR ~ 160.0 kW (1000 kW/m2 x 0.16 m2), D* = 0.461 m, dx = 0.1 m, D*/dx = 4.6 (4-10: coarse)
```

## Install and run

Requirement: [uv](https://docs.astral.sh/uv/) (it fetches Python ≥ 3.11 if needed).

```bash
uvx fds-mcp-server              # stdio server (what MCP clients start)
uvx fds-mcp-server --help
```

The PyPI distribution is **`fds-mcp-server`** (the name `fds-mcp` belongs to an
unrelated project); the package installs both commands `fds-mcp-server` and `fds-mcp`.

Options: `--workspace DIR` (only files inside `DIR` are accessible; also
`FDS_MCP_WORKSPACE`), `--http`, `--host`, `--port` (see [HTTP transport](#http-transport)).

Running FDS (environment variables of the server, see [.env.example](.env.example)):
`FDS_EXECUTABLE` (default `fds` on the PATH), `FDS_MPIEXEC` (default `mpiexec`, used
when `mpi_processes > 1`), `FDS_MCP_MAX_JOBS` (default 1). On Windows, start the server
from a shell where `fds` works (e.g. the FDS command prompt, or after `fdsinit`). Runs
keep going when the client closes the server; `fds_get_status` picks them up again
from `CHID.out` and `CHID.log`.

## Client configuration

### Claude Code

```bash
claude mcp add fds -- uvx fds-mcp-server
# confined to a project folder:
claude mcp add fds -- uvx fds-mcp-server --workspace /path/to/project
# HTTP server already running:
claude mcp add --transport http fds http://127.0.0.1:8000/mcp --header "Authorization: Bearer <token>"
```

### VS Code (GitHub Copilot, agent mode)

`.vscode/mcp.json` in the project:

```json
{
  "servers": {
    "fds": {
      "type": "stdio",
      "command": "uvx",
      "args": ["fds-mcp-server", "--workspace", "${workspaceFolder}"]
    }
  }
}
```

HTTP variant (the token is asked once and stored by VS Code):

```json
{
  "inputs": [
    { "type": "promptString", "id": "fds-token", "description": "fds-mcp token", "password": true }
  ],
  "servers": {
    "fds": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer ${input:fds-token}" }
    }
  }
}
```

### Cursor

`.cursor/mcp.json` in the project (or `~/.cursor/mcp.json` for all projects):

```json
{
  "mcpServers": {
    "fds": { "command": "uvx", "args": ["fds-mcp-server"] }
  }
}
```

HTTP variant:

```json
{
  "mcpServers": {
    "fds": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

### Other clients

- stdio: command `uvx`, arguments `["fds-mcp-server"]` (Claude Desktop, Gemini CLI
  `mcpServers`, local-model front-ends such as LM Studio…).
- HTTP: URL `http://<host>:<port>/mcp` with the header `Authorization: Bearer <token>`.
- Web-hosted assistants (e.g. ChatGPT connectors) can only reach a public HTTPS URL and
  may not accept a static bearer token: check the client's current documentation before
  exposing the server.

## HTTP transport

```bash
# bash
export FDS_MCP_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvx fds-mcp-server --http --workspace /path/to/cases          # http://127.0.0.1:8000/mcp
```

```powershell
# PowerShell
$env:FDS_MCP_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
uvx fds-mcp-server --http --workspace C:\FDS\cases
```

Security model:

- every request needs `Authorization: Bearer <FDS_MCP_TOKEN>` (16 characters minimum,
  compared in constant time); the server refuses to start without it;
- every path must resolve inside the workspace (default: the current folder); `..` and
  symbolic links pointing outside are refused; responses show paths relative to it;
- no tool runs a command chosen by the client: `fds_run_simulation` only starts the
  FDS (and `mpiexec`) programs configured on the server, without a shell, on a `.fds`
  file of the workspace; it refuses inputs that would make FDS run shell text
  (`&DUMP RESULTS_DIR`) or read files outside the workspace (`&CATF`)
  ([ADR 0007](docs/adr/0007-running-fds-from-the-server.md));
- the server listens on `127.0.0.1` by default, with the MCP SDK's DNS-rebinding
  protection; to expose it on a network, put it behind an HTTPS reverse proxy.

## Testing with MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) (needs Node.js)
lists the tools with their schemas and lets you call them by hand:

```bash
npx @modelcontextprotocol/inspector uvx fds-mcp-server            # web UI, stdio
npx @modelcontextprotocol/inspector --cli uvx fds-mcp-server --method tools/list
npx @modelcontextprotocol/inspector --cli uvx fds-mcp-server --method tools/call \
  --tool-name fds_get_guide --tool-arg topic=mesh_resolution
```

For HTTP: start the server with `--http`, then in the Inspector UI choose transport
"Streamable HTTP", URL `http://127.0.0.1:8000/mcp`, and enter the token as Bearer token
under "Authentication". From a clone, `uv run mcp dev src/fds_mcp/server.py` opens the
Inspector on the working copy.

## Development

```bash
git clone https://github.com/Skitourer/fds-mcp-server.git && cd fds-mcp-server
uv sync
uv run poe check     # ruff, format, pyright strict, pytest + coverage (same as CI)
```

- Architecture and conventions: [AGENTS.md](AGENTS.md); decisions: [docs/adr](docs/adr).
- Tests that run a real FDS (`fds` marker) are skipped unless FDS is found
  (`FDS_EXECUTABLE` or `fds` on the PATH): `uv run pytest -m fds`. In CI they run in the
  `FDS (Linux)` job, inside the `openbcl/fds` Docker image
  ([ADR 0005](docs/adr/0005-real-fds-in-ci-with-docker.md)).
- Test data (FDS verification and validation cases, NIST public domain):
  [tests/data/README.md](tests/data/README.md).
- New FDS release: `uv run python scripts/extract_namelists.py <fds>/Source FDS-x.y.z`.
- Release: release-please keeps a release PR (version, `CHANGELOG.md`) up to date from
  the Conventional Commits on `main`; merging it creates the GitHub release, which
  publishes to PyPI through `.github/workflows/publish.yml` (trusted publishing). See
  [ADR 0004](docs/adr/0004-release-please-with-a-github-app.md).

## Roadmap

1. Run a real case with the execution tools on Windows (FDS with Intel MPI).

## Licence

[MIT](LICENSE). Files under `tests/data/` come from NIST and keep their own notice
([LICENSE-NIST.md](tests/data/LICENSE-NIST.md)).

Developed with the help of Claude (Anthropic).
