# Deployment

fds-mcp works with any MCP client. Where it runs depends on which chat the users may
use and where their study data may go.

## Choose a profile

| Profile | Users chat in | fds-mcp and FDS run on | When |
|---|---|---|---|
| 1. Workstation | an MCP client on their PC (Claude Code, VS Code, Cursor, Gemini CLI…) | the same PC, over stdio | one engineer, a client the company allows; see [Install and configure](install.md) |
| 2. Internal server | a self-hosted web chat (Open WebUI) with a model hosted by the company | a server of the company network | public web chats are forbidden, or several engineers share a server |
| 3. Public connector | claude.ai, ChatGPT | a server reachable from the internet | not supported yet: these connectors need OAuth, fds-mcp only has a static [token](http.md) |

The rest of this page describes profile 2. It was tested with Open WebUI 0.13 and
Ollama on one machine, with Mistral models (`ministral-3:14b`, `mistral-small3.2`)
carrying a whole study (build a case, run it, refine the mesh, compare) without tool
errors.

## Internal server

```mermaid
flowchart LR
    browser[Engineer's browser] -- HTTPS --> proxy[Reverse proxy]
    proxy --> webui[Open WebUI]
    webui -- "HTTP 127.0.0.1, token" --> mcp[fds-mcp]
    webui --> llm[Company model server]
    mcp --> fds[FDS + MPI]
    mcp --> ws[(Workspace)]
```

Open WebUI calls fds-mcp from its own backend: running both on the same Linux server
keeps fds-mcp on `127.0.0.1`, never exposed to the network. Only Open WebUI is
published, behind the company's HTTPS reverse proxy.

### 1. FDS and fds-mcp

On the server, as a dedicated non-root user (for example `fds`):

1. Install FDS from the [NIST bundle](https://pages.nist.gov/fds-smv/downloads.html)
   and [uv](https://docs.astral.sh/uv/).
2. Create the workspace, the folder that holds the cases (for example
   `/srv/fds/cases`), writable by `fds`. Share it read-only to the engineers (SMB, NFS)
   so they can open outputs, charts and reports with their usual tools.
3. Create the token file `/etc/fds-mcp.env`, readable by `fds` only (`chmod 600`):

    ```bash
    FDS_MCP_TOKEN=<output of: python3 -c "import secrets; print(secrets.token_urlsafe(32))">
    FDS_MCP_MAX_JOBS=2
    ```

4. Create a start script `/opt/fds-mcp/start.sh` (executable). It loads the FDS
   environment, as `fdsinit` does on Windows, so FDS and Intel MPI find their libraries:

    ```bash
    #!/usr/bin/env bash
    set -euo pipefail
    source /home/fds/FDS/FDS6/bin/FDS6VARS.sh   # path of your FDS installation
    exec uvx fds-mcp-server@<version> --http --host 127.0.0.1 --port 8765 \
        --workspace /srv/fds/cases
    ```

    Pin the version (`@0.17.0` for example) and upgrade on purpose.

5. Run it as a systemd service, `/etc/systemd/system/fds-mcp.service`:

    ```ini
    [Unit]
    Description=fds-mcp (MCP server for FDS)
    After=network.target

    [Service]
    User=fds
    EnvironmentFile=/etc/fds-mcp.env
    ExecStart=/opt/fds-mcp/start.sh
    Restart=on-failure

    [Install]
    WantedBy=multi-user.target
    ```

    Then `sudo systemctl enable --now fds-mcp`. `FDS_MCP_MAX_JOBS` limits the FDS runs
    started at the same time; the others wait in the queue.

### 2. Open WebUI

Install Open WebUI on the same server (`uv tool install --python 3.12 open-webui`, then
`open-webui serve`; with Docker, use `--network=host` so the container reaches
fds-mcp on `127.0.0.1`). Keep its user accounts on (the default), or connect it to the
company directory (LDAP, OIDC).

Configure it through environment variables, which survive restarts and upgrades:

| Variable | Value | Why |
|---|---|---|
| `TOOL_SERVER_CONNECTIONS` | see below | connects fds-mcp at start-up |
| `OPENAI_API_BASE_URL`, `OPENAI_API_KEY` | the company's model API (OpenAI-compatible: vLLM, a gateway…) | the model; or `OLLAMA_BASE_URL` for an Ollama server |
| `HF_HUB_OFFLINE` | `1` | without internet access, start-up hangs downloading an embedding model |
| `RAG_EMBEDDING_ENGINE`, `RAG_EMBEDDING_MODEL` | an embedding model of the company's model server (`ollama` or `openai`) | replaces the downloaded one |

`TOOL_SERVER_CONNECTIONS` is a JSON list; `key` is the fds-mcp token, `info.id` the
name the tools are grouped under:

```json
[{"type": "mcp", "url": "http://127.0.0.1:8765/mcp", "path": "",
  "auth_type": "bearer", "key": "<FDS_MCP_TOKEN>", "config": {"enable": true},
  "info": {"id": "fds", "name": "FDS", "description": "Fire Dynamics Simulator"}}]
```

The same connection can be added by an administrator in the admin settings (tool
servers, type MCP, Streamable HTTP, Bearer authentication). With
`ENABLE_PERSISTENT_CONFIG=False` such a connection is lost at each restart: prefer the
variable.

### 3. A model preset for FDS

In Workspace, Models, create a model on top of the company model:

- **System prompt**, for example: "You assist a fire safety engineer who uses FDS. Use
  the FDS tools to act; do not guess a result the tools can give. Answer in English."
  (or the users' language);
- **Tools**: tick the FDS tool server;
- **Advanced Params**: Function Calling `Native`; temperature about 0.15; with Ollama,
  `num_ctx` of 32768 or more.

Then check in a chat: "List the files of the workspace" must call `fds_list_files`.

## Known pitfalls

- **Context too small**: with Ollama's default context (`num_ctx` 2048) the prompt is
  cut and the model does not see the tool list: it calls the wrong tool or none. The
  tool descriptions alone need several thousand tokens.
- **Tool names**: Open WebUI prefixes them with the server ID (`fds_fds_list_files`);
  this is expected, the descriptions are unchanged.
- **Small models**: models of about 14 B parameters run a study but read tool results
  less critically (for example a coarse mesh warning). Prefer the largest model the
  server can host, and read the "Points to check" of `fds_write_report`.
- **Files**: users of the web chat cannot download from the workspace; give them the
  shared folder of step 1, or ask the model for charts and reports in the chat.
- **Windows server**: the first parallel run opens Windows Firewall prompts for Intel
  MPI ([Running FDS](running-fds.md)).

## Security

- fds-mcp listens on `127.0.0.1` only, with the MCP SDK's DNS-rebinding protection; the
  token is in a file readable by the service user only, and never in a chat. If
  fds-mcp must run on another host, put an HTTPS reverse proxy in front of it that
  sends `Host: 127.0.0.1:8765` upstream (the SDK refuses other host names on loopback).
- Every tool is confined to the workspace, and no tool runs a command chosen by the
  client ([HTTP transport and security](http.md)). The service user needs no other write
  access.
- With a model hosted by the company, no study data leaves the company network: the
  browser talks to Open WebUI, Open WebUI to fds-mcp and to the model server.
- FDS runs use the server's CPUs: size `FDS_MCP_MAX_JOBS` for the machine (each run may
  use several MPI processes; the server refuses a run that asks for more CPUs than it
  has).
