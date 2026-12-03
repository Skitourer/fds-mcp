# fds-mcp

[English](README.md) · **Français**

Serveur [MCP](https://modelcontextprotocol.io) pour
[Fire Dynamics Simulator](https://github.com/firemodels/fds) (FDS, NIST). Il permet à un
assistant (Claude Code, Claude Desktop…) de **vérifier un fichier `.fds` avant de lancer
des heures de calcul**, d'en **résumer le contenu** et de **lire les résultats**
(`_hrr.csv`, `_devc.csv`). Public visé : ingénieurs et chercheurs en sécurité incendie
qui utilisent FDS.

> Statut : alpha. Le lancement de FDS (`run_simulation`, `get_status`,
> `stop_simulation`) n'est pas encore disponible : ces outils répondent « non
> disponible ».

## Outils

| Outil | Rôle |
|---|---|
| `validate_input(path)` | Vérifie un `.fds` : groupes et paramètres inconnus (référence extraite du source Fortran de FDS 6.11.2), présence de `&HEAD`, `&TIME`/`T_END`, `&MESH`, objets `OBST`/`VENT`/`DEVC` dans les maillages (`MULT` développé), références `SURF_ID`, `MATL_ID`, `PROP_ID`, `CTRL_ID`, `DEVC_ID`, `PART_ID`, `RAMP_*` non définies, ID en double, résolution D*/dx de chaque feu (seuils 4, 10, 16). Chaque constat a un niveau (`error`, `warning`, `info`) et un numéro de ligne ; un résumé lisible est joint. |
| `summarize_input(path)` | Résume le cas : CHID, durée, maillages (nombre, cellules, taille de maille), feux (HRRPUA × surface → HRR estimé), devices par `QUANTITY`, sorties demandées (`SLCF`, `BNDF`, `ISOF`, `DUMP`). |
| `read_results(directory, chid, …)` | Lit `<chid>_hrr.csv` et `<chid>_devc.csv` (y compris `CHID_n_devc.csv`) : colonnes et unités, min/max/instant du max/valeur finale, aperçu borné ; avec `column`, une colonne sur `[t_start, t_end]`, sous-échantillonnée. |
| `run_simulation`, `get_status`, `stop_simulation` | Squelettes documentés : renvoient « non disponible : FDS non installé ». Le parseur du fichier `CHID.out` utilisé par `get_status` est déjà écrit et testé. |

Exemple de résumé de `validate_input` :

```text
simple_test.fds: OK - 0 error(s), 0 warning(s), 1 info(s)
[info] line 9 &SURF: fire SURF 'BURNER': HRR ~ 160.0 kW (1000 kW/m2 x 0.16 m2), D* = 0.461 m, dx = 0.1 m, D*/dx = 4.6 (4-10: coarse)
```

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/) (il installe Python ≥ 3.10 si besoin) et Git.

```bash
git clone https://github.com/Skitourer/fds-mcp.git
cd fds-mcp
uv sync
uv run pytest
```

### Enregistrer le serveur dans Claude Code

Depuis le dossier du dépôt :

```bash
claude mcp add fds -- uv run fds-mcp
```

Pour l'utiliser depuis n'importe quel dossier, indiquer le chemin du dépôt :

```bash
claude mcp add fds -- uv run --directory /chemin/vers/fds-mcp fds-mcp
```

Vérifier avec `claude mcp list`, puis demander par exemple : « valide mon fichier
`cas.fds` et résume-le ».

Pour explorer les outils à la main : `uv run mcp dev src/fds_mcp/server.py` (inspecteur MCP).

## Développement

```bash
uv run poe check     # ruff, format, pyright strict, pytest + couverture (comme la CI)
uv run poe format
```

- Architecture et conventions : [AGENTS.md](AGENTS.md) ; décisions : [docs/adr](docs/adr).
- Données de test (cas de vérification et de validation FDS, domaine public NIST) :
  [tests/data/README.md](tests/data/README.md).
- Nouvelle version de FDS : `uv run python scripts/extract_namelists.py <fds>/Source FDS-x.y.z`
  régénère la liste de référence des namelists.

## Feuille de route

1. Installer FDS sur le PC Windows, lancer un cas test réel.
2. Implémenter `run_simulation` (processus asynchrone, `job_id`, `mpiexec` optionnel,
   exécutable via `FDS_EXECUTABLE` ou le `PATH`), `get_status` (lecture de `CHID.out`)
   et `stop_simulation` (fichier `CHID.stop`), et les valider sur de vraies sorties.

## Licence

[MIT](LICENSE). Les fichiers de `tests/data/` proviennent de NIST et gardent leur propre
mention ([LICENSE-NIST.md](tests/data/LICENSE-NIST.md)).

Projet développé avec l'aide de Claude (Anthropic).
