# Installation et configuration

## Installation et lancement

Prérequis : [uv](https://docs.astral.sh/uv/) (il installe Python ≥ 3.11 si besoin).

```bash
uvx fds-mcp-server              # serveur stdio (ce que lancent les clients MCP)
uvx fds-mcp-server --help
```

La distribution PyPI s'appelle **`fds-mcp-server`** (le nom `fds-mcp` appartient à un
projet sans rapport) ; le paquet installe les deux commandes `fds-mcp-server` et
`fds-mcp`.

## Options et variables d'environnement

| Option / variable | Rôle |
|---|---|
| `--workspace DOSSIER`, `FDS_MCP_WORKSPACE` | Seuls les fichiers de ce dossier sont accessibles. Facultatif en stdio ; dossier courant par défaut en HTTP. |
| `--http`, `--host`, `--port` | Transport HTTP streamable, voir [Transport HTTP](http.md). |
| `FDS_MCP_TOKEN` | Jeton Bearer exigé par le transport HTTP. |
| `FDS_EXECUTABLE` | Programme FDS pour [lancer FDS](running-fds.md) (par défaut `fds` dans le PATH). |
| `FDS_MPIEXEC` | Lanceur MPI quand `mpi_processes > 1` (par défaut `mpiexec` dans le PATH). |
| `FDS_MCP_MAX_JOBS` | Nombre de calculs FDS simultanés autorisés (1 par défaut) ; les suivants sont mis en file d'attente. |

Le fichier `.env.example` du dépôt les liste avec des commentaires.

## Configuration des clients

=== "Claude Code"

    ```bash
    claude mcp add fds -- uvx fds-mcp-server
    # limité à un dossier de projet :
    claude mcp add fds -- uvx fds-mcp-server --workspace /chemin/vers/projet
    # serveur HTTP déjà lancé :
    claude mcp add --transport http fds http://127.0.0.1:8000/mcp --header "Authorization: Bearer <jeton>"
    ```

=== "VS Code (Copilot)"

    `.vscode/mcp.json` dans le projet :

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

    Variante HTTP (le jeton est demandé une fois et conservé par VS Code) :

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

    `.cursor/mcp.json` dans le projet (ou `~/.cursor/mcp.json` pour tous les projets) :

    ```json
    {
      "mcpServers": {
        "fds": { "command": "uvx", "args": ["fds-mcp-server"] }
      }
    }
    ```

    Variante HTTP :

    ```json
    {
      "mcpServers": {
        "fds": {
          "url": "http://127.0.0.1:8000/mcp",
          "headers": { "Authorization": "Bearer <jeton>" }
        }
      }
    }
    ```

=== "Autres clients"

    - stdio : commande `uvx`, arguments `["fds-mcp-server"]` (Claude Desktop, Gemini CLI
      `mcpServers`, interfaces de modèles locaux comme LM Studio…).
    - HTTP : URL `http://<hôte>:<port>/mcp` avec l'en-tête `Authorization: Bearer <jeton>`.
    - Les assistants hébergés sur le web (par ex. les connecteurs ChatGPT) n'atteignent
      qu'une URL HTTPS publique et n'acceptent pas forcément un jeton statique : vérifier
      la documentation actuelle du client avant d'exposer le serveur.

## Tester avec MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) (nécessite Node.js)
affiche les outils avec leurs schémas et permet de les appeler à la main :

```bash
npx @modelcontextprotocol/inspector uvx fds-mcp-server            # interface web, stdio
npx @modelcontextprotocol/inspector --cli uvx fds-mcp-server --method tools/list
npx @modelcontextprotocol/inspector --cli uvx fds-mcp-server --method tools/call \
  --tool-name fds_get_guide --tool-arg topic=mesh_resolution
```

En HTTP : lancer le serveur avec `--http`, puis dans l'interface de l'Inspector choisir
le transport « Streamable HTTP », l'URL `http://127.0.0.1:8000/mcp`, et saisir le jeton
comme Bearer token dans « Authentication ».
