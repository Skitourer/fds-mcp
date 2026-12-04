# ADR 0008 – `MCPServer` sur le SDK `mcp` 2.x

- Statut : acceptée (2026-12) ; remplace l'ADR 0001
- Contexte : c'est dans `mcp` 2.x (2.0 en 2026-07, 2.3 aujourd'hui) que le SDK officiel
  évolue ; la 1.x a publié sa dernière version, 1.30.0, en 2026-09. La 2.x renomme
  `FastMCP` en `MCPServer` (`mcp.server.mcpserver`), reçoit l'hôte et le port au
  lancement au lieu du constructeur, renvoie un `CallToolResult` depuis `call_tool`,
  utilise des champs en snake_case (`read_only_hint`, `input_schema`) et remplace
  `httpx` par `httpx2`.
- Décision : dépendre de `mcp[cli]>=2.3,<3` et utiliser `MCPServer`. L'hôte et le port
  passent à `streamable_http_app(host=...)` (protection contre le DNS rebinding en
  boucle locale) et à uvicorn ; outils, noms, paramètres, annotations et résultats
  structurés sont inchangés. `httpx2` est déclaré dans le groupe dev pour les tests
  HTTP.
- Conséquences : seuls `server.py`, `http.py`, les imports de `tools/` et les aides de
  test changent ; les modules métier non. Les docstrings sont toujours envoyées
  brutes, donc `tools/common.tool` continue de les désindenter. Les clients voient les
  mêmes outils.
- Rejetées : rester en 1.x (plus de nouveautés, fin du support à venir) ; le paquet
  tiers `fastmcp` (pas le SDK officiel).
