# ADR 0003 – Client-neutral tools, stdio and token-protected HTTP

- Status: accepted (2026-12)
- Context: the server must work with any MCP client (Claude, Copilot/VS Code, Cursor,
  ChatGPT, Gemini CLI, local models). Clients differ in their support of resources,
  prompts and OAuth; all support tools, stdio, and (most) streamable HTTP with headers.
- Decision: every feature is a tool prefixed `fds_` with enum parameters and
  self-contained descriptions (resources only mirror the guide). Two transports: stdio
  by default, streamable HTTP with `--http`, protected by a static bearer token
  (`FDS_MCP_TOKEN`, ASGI middleware, constant-time comparison) and a mandatory workspace
  outside which every path is refused. No tool takes a command line.
- Consequences: works with clients that only know tools; HTTP needs a token set by the
  user; exposure beyond localhost requires an HTTPS reverse proxy.
- Rejected: OAuth via FastMCP `AuthSettings` (needs an authorization server, many
  clients and local setups cannot use it); no authentication on localhost (other local
  users and browsers could call it); a distribution named `fds-mcp` (taken on PyPI, so
  the distribution is `fds-mcp-server`).
