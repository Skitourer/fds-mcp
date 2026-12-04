# ADR 0001 – FastMCP on the `mcp` SDK 1.x

- Status: superseded by [ADR 0008](0008-mcp-2x-mcpserver.md) (2026-12)
- Context: the server must use the official `mcp` Python SDK with FastMCP, like
  `bewygs/cfast-mcp`. In `mcp` 2.x FastMCP was renamed `MCPServer` (`mcp.server.mcpserver`)
  with a different API; the 1.x line (1.30) is still maintained.
- Decision: depend on `mcp[cli]>=1.27,<2` and use `mcp.server.fastmcp.FastMCP`. Tools
  return `dict` results, exposed as MCP structured content.
- Consequences: same patterns as cfast-mcp; a later move to 2.x touches only
  `server.py`, `tools/` and the test fixture, not the business modules.
- Rejected: `mcp` 2.x `MCPServer` now (not what was asked, few examples yet);
  third-party `fastmcp` package (not the official SDK).
