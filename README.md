# fds-mcp-server

**English** · [Français](README.fr.md)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24865874.svg)](https://doi.org/10.5281/zenodo.24865874)

[MCP](https://modelcontextprotocol.io) server for
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). Any MCP
client (Claude, GitHub Copilot in VS Code, Cursor, Gemini CLI, ChatGPT, local models)
can **check an `.fds` file before spending hours of CPU on it**, **summarise the case**,
**run FDS and follow the run**, **read the results** (`_hrr.csv`, `_devc.csv`, slices), **plot them as images**, **write a study report**
and get **FDS modelling help**. Intended for fire safety engineers and researchers who
use FDS.

> Status: alpha.

![fds_validate_input result in MCP Inspector](https://raw.githubusercontent.com/Skitourer/fds-mcp-server/main/docs/en/assets/inspector.png)

## Quick start

Requirement: [uv](https://docs.astral.sh/uv/) (it fetches Python ≥ 3.11 if needed).

```bash
uvx fds-mcp-server --version                  # check the install
claude mcp add fds -- uvx fds-mcp-server      # example: register it in Claude Code
```

Other clients start the same command (`uvx`, arguments `["fds-mcp-server"]`); see
[client configuration](https://skitourer.github.io/fds-mcp-server/install/#client-configuration).
The PyPI distribution is **`fds-mcp-server`** (`fds-mcp` belongs to another project).

## Documentation

**<https://skitourer.github.io/fds-mcp-server/>**: installation and clients, the
`fds_` tools, running FDS, HTTP transport and its security model, architecture,
contributing and design decisions (ADR).

## Citation

To cite fds-mcp-server, use the metadata in [CITATION.cff](CITATION.cff) (GitHub's
"Cite this repository" button) or the Zenodo DOI
[10.5281/zenodo.24865874](https://doi.org/10.5281/zenodo.24865874), which always
points to the latest version.

## Licence

[MIT](LICENSE). Files under `tests/data/` come from NIST and keep their own notice
([LICENSE-NIST.md](tests/data/LICENSE-NIST.md)).

Developed with the help of Claude (Anthropic).
