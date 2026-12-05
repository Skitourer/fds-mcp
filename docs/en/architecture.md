# Architecture

The server is a thin MCP layer over pure business modules. Tools only check paths and
turn exceptions into `ToolError` messages that say what to do next.

```mermaid
flowchart LR
    client[MCP client] -- stdio or HTTP + token --> server[server.py / http.py<br>MCPServer]
    server --> tools[tools/<br>paths, ToolError]
    tools --> parser[parser.py<br>namelist records]
    parser --> validation[validation.py<br>summary.py]
    validation --> geometry[geometry.py<br>fires.py]
    tools --> results[results.py<br>comparison.py<br>slices.py<br>hrrcheck.py<br>plots.py<br>report.py]
    tools --> runner[runner.py<br>FDS processes]
    runner --> outfile[outfile.py<br>CHID.out]
    tools --> guide[guide.py<br>data/guide]
```

| Module | Role |
|---|---|
| `parser.py` | Namelist records → `NamelistRecord(group, params, line)` (own parser, [ADR 0002](adr/0002-own-namelist-parser.md)). |
| `reference.py` | Known groups and parameters, extracted from the FDS 6.11.2 `Source/*.f90`. |
| `geometry.py`, `fires.py` | Meshes with `MULT` expansion, boxes, burning surfaces, HRR estimate, D*/dx. |
| `validation.py`, `summary.py` | `fds_validate_input` checks and `fds_summarize_input` (pure). |
| `results.py`, `slices.py` | FDS CSV reader; `CHID.smv` index and `.sf` slice reader ([ADR 0006](adr/0006-own-slice-reader.md)). |
| `hrrcheck.py` | HRR obtained against the HRR prescribed by the burners (`hrr_check`, [ADR 0013](adr/0013-hrr-check.md)). |
| `comparison.py` | One column of several runs aligned on the reference times ([ADR 0011](adr/0011-comparing-runs.md)). |
| `plots.py` | PNG charts: curves over time and plane slice maps, with matplotlib ([ADR 0018](adr/0018-charts-as-images.md)). |
| `report.py` | Study report: Markdown text and charts from the readers above, report folder ([ADR 0019](adr/0019-study-report.md)). |
| `runner.py`, `outfile.py` | Launch checks and FDS processes; `CHID.out` parser ([ADR 0007](adr/0007-running-fds-from-the-server.md)). |
| `steps.py` | Speed and remaining time from `CHID_steps.csv` (`fds_get_status`). |
| `inputedit.py` | Sets or removes one parameter of an input file, keeping the rest of the text (restart, [ADR 0012](adr/0012-restart-edits-the-input-file.md); `fds_edit_input`). |
| `casebuilder.py` | Room fire input file from a structured description (`fds_build_case`, [ADR 0016](adr/0016-case-builder.md)). |
| `vehicles.py` | Vehicle design fire curve and HF of batteries, with their sources ([ADR 0021](adr/0021-vehicle-design-fires.md)). |
| `variants.py` | Variant of an input file: new CHID, parameter changes, cell size (`fds_create_variant`, [ADR 0017](adr/0017-case-variants.md)). |
| `files.py` | Lists a workspace folder, reads and writes `.fds` files for clients without file access ([ADR 0015](adr/0015-tools-write-input-files.md)). |
| `guide.py` | `fds_get_guide` topics (`data/guide/*.md`). |
| `tools/` | MCP layer: registration, workspace confinement (`PathPolicy`), one module per tool family. |
| `server.py`, `http.py`, `config.py` | Command line, stdio and streamable HTTP behind the bearer token, settings. |

Client-neutral rules for every tool ([ADR 0003](adr/0003-client-neutral-tools-and-http.md)):
a tool rather than a resource or prompt, `fds_` prefix, simple typed parameters with
enums, self-contained descriptions, compact structured output with bounded lists, paths
through the workspace policy, no command line accepted from the client.
