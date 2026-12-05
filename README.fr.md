# fds-mcp-server

[English](README.md) · **Français**

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24865874.svg)](https://doi.org/10.5281/zenodo.24865874)

Serveur [MCP](https://modelcontextprotocol.io) pour
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). N'importe quel
client MCP (Claude, GitHub Copilot dans VS Code, Cursor, Gemini CLI, ChatGPT, modèles
locaux) peut **vérifier un fichier `.fds` avant de lancer des heures de calcul**,
**résumer le cas**, **lancer FDS et suivre le calcul**, **lire les résultats**
(`_hrr.csv`, `_devc.csv`, slices) et obtenir de **l'aide à la modélisation FDS**. Public
visé : ingénieurs et chercheurs en sécurité incendie qui utilisent FDS.

> Statut : alpha.

![Résultat de fds_validate_input dans MCP Inspector](https://raw.githubusercontent.com/Skitourer/fds-mcp-server/main/docs/en/assets/inspector.png)

## Démarrage rapide

Prérequis : [uv](https://docs.astral.sh/uv/) (il installe Python ≥ 3.11 si besoin).

```bash
uvx fds-mcp-server --version                  # vérifier l'installation
claude mcp add fds -- uvx fds-mcp-server      # exemple : l'enregistrer dans Claude Code
```

Les autres clients lancent la même commande (`uvx`, arguments `["fds-mcp-server"]`) ;
voir la [configuration des clients](https://skitourer.github.io/fds-mcp-server/fr/install/#configuration-des-clients).
La distribution PyPI est **`fds-mcp-server`** (`fds-mcp` appartient à un autre projet).

## Documentation

**<https://skitourer.github.io/fds-mcp-server/fr/>** : installation et clients, les
outils `fds_`, lancement de FDS, transport HTTP et son modèle de sécurité, architecture,
contribution et décisions de conception (ADR).

## Citation

Pour citer fds-mcp-server, utilisez les métadonnées de [CITATION.cff](CITATION.cff)
(bouton « Cite this repository » de GitHub) ou le DOI Zenodo
[10.5281/zenodo.24865874](https://doi.org/10.5281/zenodo.24865874), qui pointe
toujours vers la dernière version.

## Licence

[MIT](LICENSE). Les fichiers de `tests/data/` viennent du NIST et gardent leur propre
mention ([LICENSE-NIST.md](tests/data/LICENSE-NIST.md)).

Développé avec l'aide de Claude (Anthropic).
