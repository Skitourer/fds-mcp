# HTTP transport and security

## Start the HTTP server

=== "bash"

    ```bash
    export FDS_MCP_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
    uvx fds-mcp-server --http --workspace /path/to/cases          # http://127.0.0.1:8000/mcp
    ```

=== "PowerShell"

    ```powershell
    $env:FDS_MCP_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
    uvx fds-mcp-server --http --workspace C:\FDS\cases
    ```

Clients connect to `http://<host>:<port>/mcp` with `Authorization: Bearer <token>`
([client configuration](install.md#client-configuration)).

## Security model

- Every request needs `Authorization: Bearer <FDS_MCP_TOKEN>` (16 characters minimum,
  compared in constant time); the server refuses to start without it.
- Every path must resolve inside the workspace (default: the current folder); `..` and
  symbolic links pointing outside are refused; responses show paths relative to it.
- No tool runs a command chosen by the client: `fds_run_simulation` only starts the FDS
  (and `mpiexec`) programs configured on the server, without a shell, on a `.fds` file
  of the workspace. It refuses inputs that would make FDS run shell text
  (`&DUMP RESULTS_DIR`, passed unquoted to `mkdir -p` by FDS), read files outside the
  workspace (`&CATF`), or file names with shell characters; FDS does not receive
  `FDS_MCP_TOKEN`.
- The only files tools write are `.fds` input files (`fds_write_input`,
  `fds_edit_input`, `fds_build_case`, `fds_create_variant`, and `fds_run_simulation` for `restart`/`t_end`) and their
  `NAME.fds.bak`, inside the workspace, at most 1 MB each; a file being run or queued
  is not changed; a link planted as the backup name is replaced, not followed.
  `fds_write_report` writes `report.md` and PNG files in `CHID_report/`; a remote
  run writes `CHID.job.sh`, `CHID.remote.json` and the outputs copied back, next to
  the input file.
- Remote runs reach only the host set by `FDS_MCP_REMOTE_HOST`, with the system's
  OpenSSH client in batch mode (keys, never passwords); values placed in remote
  commands are validated and quoted ([Running FDS](running-fds.md#remote-runs)).
- The server listens on `127.0.0.1` by default, with the MCP SDK's DNS-rebinding
  protection; to expose it on a network, put it behind an HTTPS reverse proxy.

Running fds-mcp for a team on a company server, with a self-hosted web chat: see
[Deployment](deployment.md).

Design: [ADR 0003](adr/0003-client-neutral-tools-and-http.md),
[ADR 0007](adr/0007-running-fds-from-the-server.md),
[ADR 0015](adr/0015-tools-write-input-files.md).
