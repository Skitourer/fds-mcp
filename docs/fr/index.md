# fds-mcp-server

Serveur [MCP](https://modelcontextprotocol.io) pour
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). N'importe quel
client MCP — Claude, GitHub Copilot dans VS Code, Cursor, Gemini CLI, ChatGPT, modèles
locaux — peut :

- **vérifier un fichier `.fds`** avant de lancer des heures de calcul ;
- **résumer le cas** : maillages, cellules, feux, capteurs, sorties ;
- **lancer FDS et suivre le calcul**, puis l'arrêter proprement ;
- **lire les résultats** : `_hrr.csv`, `_devc.csv` et fichiers de slices, et **les
  tracer** en images (courbes, cartes de slices) et **rédiger un rapport d'étude** ;
- obtenir de **l'aide à la modélisation FDS** (résolution du maillage, bonnes
  pratiques, erreurs fréquentes).

Public visé : ingénieurs et chercheurs en sécurité incendie qui utilisent FDS.
Statut : alpha.

![MCP Inspector appelant fds_validate_input](assets/inspector.png)

## Démarrage rapide

```bash
uvx fds-mcp-server --version                 # nécessite uv : https://docs.astral.sh/uv/
claude mcp add fds -- uvx fds-mcp-server     # ou un autre client MCP, voir Installation
```

Demandez ensuite à votre assistant, par exemple : *« Vérifie `cases/room.fds`,
résume-le et dis-moi si le maillage résout correctement le feu. »*

## Pour aller plus loin

- [Installer et configurer](install.md) le serveur dans votre client MCP.
- [Outils](tools.md) : ce que fait et renvoie chaque outil.
- [Lancer FDS](running-fds.md) depuis le serveur.
- [Feux de véhicules](vehicle-fires.md) : voitures thermiques et électriques, HF.
- [Transport HTTP et sécurité](http.md) pour un usage distant ou partagé.
- [Architecture](architecture.md), [Contribuer](contributing.md) et
  [Décisions](adr/index.md) pour les développeurs.

Le projet est sous licence MIT et développé avec l'aide de Claude (Anthropic).
