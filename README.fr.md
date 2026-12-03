# fds-mcp

[English](README.md) · **Français**

Serveur [MCP](https://modelcontextprotocol.io) pour
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). N'importe quel
client MCP — Claude, GitHub Copilot dans VS Code, Cursor, Gemini CLI, ChatGPT, modèles
locaux — peut **vérifier un fichier `.fds` avant de lancer des heures de calcul**,
**résumer le cas**, **lire les résultats** (`_hrr.csv`, `_devc.csv`) et obtenir de
**l'aide à la modélisation FDS**. Public visé : ingénieurs et chercheurs en sécurité
incendie qui utilisent FDS.

> Statut : alpha. Le lancement de FDS depuis le serveur (`fds_run_simulation`,
> `fds_get_status`, `fds_stop_simulation`) n'est pas encore disponible : ces outils
> répondent « non disponible ».

## Outils

Tout est exposé sous forme d'outils (aucun client n'a besoin des resources ou des
prompts) ; les noms commencent par `fds_`, les choix sont des énumérations.

| Outil | Rôle |
|---|---|
| `fds_validate_input(path, min_level)` | Vérifie un `.fds` : groupes/paramètres inconnus (référence extraite du source de FDS 6.11.2), `&HEAD`, `&TIME`/`T_END`, `&MESH`, OBST/VENT/DEVC dans les maillages (`MULT` développé), références `SURF_ID`/`MATL_ID`/`PROP_ID`/`CTRL_ID`/`DEVC_ID`/`PART_ID`/`RAMP` non définies, ID en double, D*/dx de chaque feu, cellules mal réparties entre processus MPI (`MESH`/`MPI_PROCESS`). Chaque constat a un niveau (`error`, `warning`, `info`), un code et une ligne ; `min_level` les filtre. |
| `fds_summarize_input(path)` | Maillages, cellules, tailles de maille, durée, feux (HRRPUA × surface → HRR), devices par `QUANTITY`, sorties demandées. |
| `fds_read_results(directory, chid, file, column, t_start, t_end, …)` | `file` = `all`/`hrr`/`devc` : colonnes, unités, min/max/instant du max/valeur finale, aperçu borné ; avec `column`, une série sur une plage de temps, sous-échantillonnée. |
| `fds_read_slice(directory, chid, slice_number, t_start, t_end, max_times)` | Sans `slice_number` : les slices structurées (`&SLCF`) du cas, numérotées, avec grandeur, unité et plan (`y = 0.4 m`). Avec un numéro : minimum, maximum et moyenne de ce plan sur tous les maillages à chaque instant de sortie (liste bornée), extrêmes globaux avec instant et position. Lit directement `CHID.smv` et `CHID_*.sf`. |
| `fds_get_guide(topic)` | `topic` = `workflow`, `mesh_resolution` (D*/dx, table des tailles de maille), `best_practices`, `common_errors`, `outputs`. Aussi publié en resources `fds://guide/{topic}` pour les clients qui les utilisent. |
| `fds_run_simulation`, `fds_get_status`, `fds_stop_simulation` | Squelettes documentés (« non disponible : FDS non installé »). Le parseur de `CHID.out` destiné à `fds_get_status` est écrit et testé. |

Exemple de résumé de `fds_validate_input` :

```text
simple_test.fds: OK - 0 error(s), 0 warning(s), 1 info(s)
[info] line 9 &SURF: fire SURF 'BURNER': HRR ~ 160.0 kW (1000 kW/m2 x 0.16 m2), D* = 0.461 m, dx = 0.1 m, D*/dx = 4.6 (4-10: coarse)
```

## Installation et lancement

Prérequis : [uv](https://docs.astral.sh/uv/) (il installe Python ≥ 3.10 si besoin).

```bash
uvx fds-mcp-server              # serveur stdio (ce que lancent les clients MCP)
uvx fds-mcp-server --help
```

La distribution PyPI s'appelle **`fds-mcp-server`** (le nom `fds-mcp` appartient à un
projet sans rapport) ; le paquet installe les deux commandes `fds-mcp-server` et
`fds-mcp`.

Options : `--workspace DOSSIER` (seuls les fichiers de ce dossier sont accessibles ;
aussi `FDS_MCP_WORKSPACE`), `--http`, `--host`, `--port` (voir
[Transport HTTP](#transport-http)).

## Configuration des clients

### Claude Code

```bash
claude mcp add fds -- uvx fds-mcp-server
# limité à un dossier de projet :
claude mcp add fds -- uvx fds-mcp-server --workspace /chemin/vers/projet
# serveur HTTP déjà lancé :
claude mcp add --transport http fds http://127.0.0.1:8000/mcp --header "Authorization: Bearer <jeton>"
```

### VS Code (GitHub Copilot, mode agent)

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
    { "type": "promptString", "id": "fds-token", "description": "fds-mcp token", "password": true }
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

### Cursor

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

### Autres clients

- stdio : commande `uvx`, arguments `["fds-mcp-server"]` (Claude Desktop, Gemini CLI
  `mcpServers`, interfaces de modèles locaux comme LM Studio…).
- HTTP : URL `http://<hôte>:<port>/mcp` avec l'en-tête `Authorization: Bearer <jeton>`.
- Les assistants hébergés sur le web (par ex. les connecteurs ChatGPT) n'atteignent
  qu'une URL HTTPS publique et n'acceptent pas forcément un jeton statique : vérifier la
  documentation actuelle du client avant d'exposer le serveur.

## Transport HTTP

```bash
# bash
export FDS_MCP_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvx fds-mcp-server --http --workspace /chemin/vers/cas          # http://127.0.0.1:8000/mcp
```

```powershell
# PowerShell
$env:FDS_MCP_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
uvx fds-mcp-server --http --workspace C:\FDS\cas
```

Modèle de sécurité :

- chaque requête doit porter `Authorization: Bearer <FDS_MCP_TOKEN>` (16 caractères
  minimum, comparaison à temps constant) ; sans jeton, le serveur refuse de démarrer ;
- tout chemin doit se résoudre dans le dossier de travail (par défaut le dossier
  courant) ; `..` et les liens symboliques qui en sortent sont refusés ; les réponses
  donnent les chemins relatifs à ce dossier ;
- aucun outil n'exécute de commande choisie par le client (le futur
  `fds_run_simulation` ne lancera que l'exécutable FDS configuré sur le serveur) ;
- écoute sur `127.0.0.1` par défaut, avec la protection contre le DNS rebinding de
  FastMCP ; pour l'exposer sur un réseau, le placer derrière un reverse proxy HTTPS.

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
comme Bearer token dans « Authentication ». Depuis un clone,
`uv run mcp dev src/fds_mcp/server.py` ouvre l'Inspector sur la copie de travail.

## Développement

```bash
git clone https://github.com/Skitourer/fds-mcp-server.git && cd fds-mcp-server
uv sync
uv run poe check     # ruff, format, pyright strict, pytest + couverture (comme la CI)
```

- Architecture et conventions : [AGENTS.md](AGENTS.md) ; décisions : [docs/adr](docs/adr).
- Les tests qui lancent un vrai FDS (marqueur `fds`) sont ignorés si FDS est introuvable
  (`FDS_EXECUTABLE` ou `fds` dans le PATH) : `uv run pytest -m fds`. En CI, ils tournent
  dans le job `FDS (Linux)`, dans l'image Docker `openbcl/fds`
  ([ADR 0005](docs/adr/0005-real-fds-in-ci-with-docker.fr.md)).
- Données de test (cas de vérification et de validation FDS, domaine public NIST) :
  [tests/data/README.md](tests/data/README.md).
- Nouvelle version de FDS : `uv run python scripts/extract_namelists.py <fds>/Source FDS-x.y.z`.
- Publication : release-please tient à jour une PR de version (version, `CHANGELOG.md`)
  à partir des Conventional Commits de `main` ; la fusionner crée la release GitHub, qui
  publie sur PyPI via `.github/workflows/publish.yml` (trusted publishing). Voir
  l'[ADR 0004](docs/adr/0004-release-please-with-a-github-app.fr.md).

## Feuille de route

1. Installer FDS sur le PC Windows, lancer un cas test réel.
2. Implémenter `fds_run_simulation` (processus asynchrone, `job_id`, `mpiexec`
   optionnel, exécutable via `FDS_EXECUTABLE` ou le `PATH`), `fds_get_status` (lecture
   de `CHID.out`) et `fds_stop_simulation` (`CHID.stop`), et les valider sur de vraies
   sorties.

## Licence

[MIT](LICENSE). Les fichiers de `tests/data/` proviennent de NIST et gardent leur propre
mention ([LICENSE-NIST.md](tests/data/LICENSE-NIST.md)).

Projet développé avec l'aide de Claude (Anthropic).
