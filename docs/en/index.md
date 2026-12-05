# fds-mcp-server

[MCP](https://modelcontextprotocol.io) server for
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). Any MCP client —
Claude, GitHub Copilot in VS Code, Cursor, Gemini CLI, ChatGPT, local models — can:

- **check an `.fds` file** before spending hours of CPU on it;
- **summarise the case**: meshes, cells, fires, devices, outputs;
- **run FDS and follow the run**, then stop it cleanly;
- **read the results**: `_hrr.csv`, `_devc.csv` and slice files, and **plot them** as
  images (curves, slice maps) and **write a study report** with them;
- get **FDS modelling help** (mesh resolution, best practices, common errors).

Intended for fire safety engineers and researchers who use FDS. Status: alpha.

![MCP Inspector calling fds_validate_input](assets/inspector.png)

## Quick start

```bash
uvx fds-mcp-server --version                 # needs uv: https://docs.astral.sh/uv/
claude mcp add fds -- uvx fds-mcp-server     # or any other MCP client, see Install
```

Then ask your assistant, for instance: *"Check `cases/room.fds`, summarise it and tell me
whether the mesh resolves the fire."*

## Where next

- [Install and configure](install.md) the server in your MCP client.
- [Tools](tools.md): what each tool does and returns.
- [Running FDS](running-fds.md) from the server.
- [Vehicle fires](vehicle-fires.md): combustion and electric cars, HF.
- [HTTP transport and security](http.md) for remote or shared use.
- [Architecture](architecture.md), [Contributing](contributing.md) and
  [Decisions](adr/index.md) for developers.

The project is MIT-licensed and developed with the help of Claude (Anthropic).
