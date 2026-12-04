# Install and configure

## Install and run

Requirement: [uv](https://docs.astral.sh/uv/) (it fetches Python ≥ 3.11 if needed).

```bash
uvx fds-mcp-server              # stdio server (what MCP clients start)
uvx fds-mcp-server --help
```

The PyPI distribution is **`fds-mcp-server`** (the name `fds-mcp` belongs to an
unrelated project); the package installs both commands `fds-mcp-server` and `fds-mcp`.

## Options and environment variables

| Option / variable | Meaning |
|---|---|
| `--workspace DIR`, `FDS_MCP_WORKSPACE` | Only files inside `DIR` are accessible. Optional for stdio; defaults to the current folder for HTTP. |
| `--http`, `--host`, `--port` | Streamable HTTP transport, see [HTTP transport](http.md). |
| `FDS_MCP_TOKEN` | Bearer token required by the HTTP transport. |
| `FDS_EXECUTABLE` | FDS program for [running FDS](running-fds.md) (default: `fds` on the PATH). |
| `FDS_MPIEXEC` | MPI launcher when `mpi_processes > 1` (default: `mpiexec` on the PATH). |
| `FDS_MCP_MAX_JOBS` | FDS runs allowed at the same time (default 1); further runs are queued. |

The repository's `.env.example` lists them with comments.

## Client configuration

=== "Claude Code"

    ```bash
    claude mcp add fds -- uvx fds-mcp-server
    # confined to a project folder:
    claude mcp add fds -- uvx fds-mcp-server --workspace /path/to/project
    # HTTP server already running:
    claude mcp add --transport http fds http://127.0.0.1:8000/mcp --header "Authorization: Bearer <token>"
    ```

=== "VS Code (Copilot)"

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
        { "type": "promptString", "id": "fds-token", "description": "fds-mcp-server token", "password": true }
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

=== "Cursor"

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

=== "Other clients"

    - stdio: command `uvx`, arguments `["fds-mcp-server"]` (Claude Desktop, Gemini CLI
      `mcpServers`, local-model front-ends such as LM Studio…).
    - HTTP: URL `http://<host>:<port>/mcp` with the header `Authorization: Bearer <token>`.
    - Web-hosted assistants (e.g. ChatGPT connectors) can only reach a public HTTPS URL
      and may not accept a static bearer token: check the client's current
      documentation before exposing the server.

## Testing with MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) (needs Node.js) lists
the tools with their schemas and lets you call them by hand:

```bash
npx @modelcontextprotocol/inspector uvx fds-mcp-server            # web UI, stdio
npx @modelcontextprotocol/inspector --cli uvx fds-mcp-server --method tools/list
npx @modelcontextprotocol/inspector --cli uvx fds-mcp-server --method tools/call \
  --tool-name fds_get_guide --tool-arg topic=mesh_resolution
```

For HTTP: start the server with `--http`, then in the Inspector UI choose transport
"Streamable HTTP", URL `http://127.0.0.1:8000/mcp`, and enter the token as Bearer token
under "Authentication".
