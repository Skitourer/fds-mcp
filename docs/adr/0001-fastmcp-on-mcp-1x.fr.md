# ADR 0001 – FastMCP sur le SDK `mcp` 1.x

- Statut : remplacée par l'[ADR 0008](0008-mcp-2x-mcpserver.fr.md) (2026-12)
- Contexte : le serveur doit utiliser le SDK Python officiel `mcp` avec FastMCP, comme
  `bewygs/cfast-mcp`. Dans `mcp` 2.x, FastMCP a été renommé `MCPServer`
  (`mcp.server.mcpserver`) avec une autre API ; la branche 1.x (1.30) reste maintenue.
- Décision : dépendre de `mcp[cli]>=1.27,<2` et utiliser `mcp.server.fastmcp.FastMCP`. Les
  outils renvoient des `dict`, exposés comme contenu structuré MCP.
- Conséquences : mêmes motifs que cfast-mcp ; un passage ultérieur à 2.x ne touche que
  `server.py`, `tools/` et la fixture de test, pas les modules métier.
- Écartés : `MCPServer` de `mcp` 2.x dès maintenant (pas ce qui était demandé, peu
  d'exemples) ; le paquet tiers `fastmcp` (pas le SDK officiel).
