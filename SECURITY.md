# Security policy

Please report vulnerabilities privately through GitHub's
[private vulnerability reporting](https://github.com/Skitourer/fds-mcp-server/security/advisories/new),
not in public issues.

Security model (details in the README, "HTTP transport"):

- stdio (default): the server runs with the rights of the user who starts it and reads
  the files whose paths the MCP client sends; `--workspace` restricts them to a folder.
- HTTP (`--http`): every request needs the bearer token `FDS_MCP_TOKEN`; every path must
  stay inside the workspace; the server listens on 127.0.0.1 by default. Put it behind
  an HTTPS reverse proxy before exposing it on a network.
- No tool runs a command chosen by the client.
