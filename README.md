# fds-mcp

**English** · [Français](README.fr.md)

[MCP](https://modelcontextprotocol.io) server for
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). It lets an
assistant (Claude Code, Claude Desktop…) **check an `.fds` file before spending hours of
CPU on it**, **summarise its content** and **read the results** (`_hrr.csv`,
`_devc.csv`). Intended for fire safety engineers and researchers who use FDS.

> Status: alpha. Running FDS (`run_simulation`, `get_status`, `stop_simulation`) is not
> available yet: these tools answer "not available".

## Tools

| Tool | Purpose |
|---|---|
| `validate_input(path)` | Checks an `.fds` file: unknown groups and parameters (reference extracted from the FDS 6.11.2 Fortran source), presence of `&HEAD`, `&TIME`/`T_END`, `&MESH`, `OBST`/`VENT`/`DEVC` objects inside the meshes (`MULT` expanded), undefined `SURF_ID`, `MATL_ID`, `PROP_ID`, `CTRL_ID`, `DEVC_ID`, `PART_ID`, `RAMP_*` references, duplicate IDs, D*/dx resolution of each fire (thresholds 4, 10, 16). Each finding has a level (`error`, `warning`, `info`) and a line number; a readable summary is included. |
| `summarize_input(path)` | Summarises the case: CHID, duration, meshes (count, cells, cell size), fires (HRRPUA × area → estimated HRR), devices by `QUANTITY`, requested outputs (`SLCF`, `BNDF`, `ISOF`, `DUMP`). |
| `read_results(directory, chid, …)` | Reads `<chid>_hrr.csv` and `<chid>_devc.csv` (`CHID_n_devc.csv` included): columns and units, min/max/time of max/final value, bounded preview; with `column`, one column over `[t_start, t_end]`, downsampled. |
| `run_simulation`, `get_status`, `stop_simulation` | Documented placeholders: they answer "not available: FDS is not installed". The `CHID.out` parser that `get_status` will use is already written and tested. |

Example `validate_input` summary:

```text
simple_test.fds: OK - 0 error(s), 0 warning(s), 1 info(s)
[info] line 9 &SURF: fire SURF 'BURNER': HRR ~ 160.0 kW (1000 kW/m2 x 0.16 m2), D* = 0.461 m, dx = 0.1 m, D*/dx = 4.6 (4-10: coarse)
```

## Installation

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python ≥ 3.10 if needed) and Git.

```bash
git clone https://github.com/Skitourer/fds-mcp.git
cd fds-mcp
uv sync
uv run pytest
```

### Register the server in Claude Code

From the repository folder:

```bash
claude mcp add fds -- uv run fds-mcp
```

To use it from any folder, give the repository path:

```bash
claude mcp add fds -- uv run --directory /path/to/fds-mcp fds-mcp
```

Check with `claude mcp list`, then ask for instance: "validate my file `case.fds` and
summarise it".

To explore the tools by hand: `uv run mcp dev src/fds_mcp/server.py` (MCP inspector).

## Development

```bash
uv run poe check     # ruff, format, pyright strict, pytest + coverage (same as CI)
uv run poe format
```

- Architecture and conventions: [AGENTS.md](AGENTS.md); decisions: [docs/adr](docs/adr).
- Test data (FDS verification and validation cases, NIST public domain):
  [tests/data/README.md](tests/data/README.md).
- New FDS release: `uv run python scripts/extract_namelists.py <fds>/Source FDS-x.y.z`
  regenerates the namelist reference.

## Roadmap

1. Install FDS on the Windows PC, run a real test case.
2. Implement `run_simulation` (asynchronous process, `job_id`, optional `mpiexec`,
   executable from `FDS_EXECUTABLE` or the `PATH`), `get_status` (reads `CHID.out`) and
   `stop_simulation` (`CHID.stop` file), and validate them on real outputs.

## Licence

[MIT](LICENSE). Files under `tests/data/` come from NIST and keep their own notice
([LICENSE-NIST.md](tests/data/LICENSE-NIST.md)).

Developed with the help of Claude (Anthropic).
