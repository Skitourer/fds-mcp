# ADR 0008 – `MCPServer` on the `mcp` SDK 2.x

- Status: accepted (2026-12); supersedes ADR 0001
- Context: `mcp` 2.x (2.0 in 2026-07, 2.3 today) is where the official SDK evolves;
  1.x last shipped 1.30.0 in 2026-09. 2.x renames `FastMCP` to `MCPServer`
  (`mcp.server.mcpserver`), takes host and port at run time instead of in the
  constructor, returns `CallToolResult` from `call_tool`, uses snake_case model fields
  (`read_only_hint`, `input_schema`) and replaces `httpx` with `httpx2`.
- Decision: depend on `mcp[cli]>=2.3,<3` and use `MCPServer`. Host and port go to
  `streamable_http_app(host=...)` (DNS-rebinding protection on loopback) and uvicorn;
  tools, names, parameters, annotations and structured results are unchanged.
  `httpx2` is declared in the dev group for the HTTP tests.
- Consequences: only `server.py`, `http.py`, `tools/` imports and test helpers changed;
  business modules did not. Docstrings are still sent raw, so `tools/common.tool`
  keeps dedenting them. Clients see the same tools.
- Rejected: staying on 1.x (no new features, end of support to come); the third-party
  `fastmcp` package (not the official SDK).
