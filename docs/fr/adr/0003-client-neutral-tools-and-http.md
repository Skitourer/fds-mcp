# ADR 0003 – Outils neutres vis-à-vis du client, stdio et HTTP protégé par jeton

- Statut : accepté (2026-12)
- Contexte : le serveur doit fonctionner avec n'importe quel client MCP (Claude,
  Copilot/VS Code, Cursor, ChatGPT, Gemini CLI, modèles locaux). Les clients diffèrent
  dans leur prise en charge des resources, prompts et d'OAuth ; tous gèrent les outils et
  stdio, et la plupart le HTTP streamable avec en-têtes.
- Décision : chaque fonctionnalité est un outil préfixé `fds_`, avec paramètres en
  énumérations et descriptions autonomes (les resources ne font que refléter le guide).
  Deux transports : stdio par défaut, HTTP streamable avec `--http`, protégé par un jeton
  bearer statique (`FDS_MCP_TOKEN`, middleware ASGI, comparaison à temps constant) et un
  dossier de travail obligatoire hors duquel tout chemin est refusé. Aucun outil ne prend
  de ligne de commande.
- Conséquences : compatible avec les clients qui ne connaissent que les outils ; le HTTP
  exige un jeton défini par l'utilisateur ; une exposition au-delà de localhost exige un
  reverse proxy HTTPS.
- Écartés : OAuth via `AuthSettings` de FastMCP (nécessite un serveur d'autorisation,
  inutilisable pour beaucoup de clients et d'installations locales) ; pas
  d'authentification en local (d'autres utilisateurs ou navigateurs locaux pourraient
  l'appeler) ; une distribution nommée `fds-mcp` (pris sur PyPI, d'où `fds-mcp-server`).
