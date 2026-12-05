# Architecture

Le serveur est une fine couche MCP au-dessus de modules métier purs. Les outils se
contentent de vérifier les chemins et de transformer les exceptions en messages
`ToolError` qui disent quoi faire ensuite.

```mermaid
flowchart LR
    client[Client MCP] -- stdio ou HTTP + jeton --> server[server.py / http.py<br>MCPServer]
    server --> tools[tools/<br>chemins, ToolError]
    tools --> parser[parser.py<br>enregistrements namelist]
    parser --> validation[validation.py<br>summary.py]
    validation --> geometry[geometry.py<br>fires.py]
    tools --> results[results.py<br>comparison.py<br>slices.py<br>hrrcheck.py<br>plots.py<br>report.py]
    tools --> runner[runner.py<br>processus FDS]
    runner --> outfile[outfile.py<br>CHID.out]
    tools --> guide[guide.py<br>data/guide]
```

| Module | Rôle |
|---|---|
| `parser.py` | Enregistrements namelist → `NamelistRecord(group, params, line)` (parseur maison, [ADR 0002](adr/0002-own-namelist-parser.md)). |
| `reference.py` | Groupes et paramètres connus, extraits de `Source/*.f90` de FDS 6.11.2. |
| `geometry.py`, `fires.py` | Maillages avec développement des `MULT`, boîtes, surfaces en feu, estimation du HRR, D*/dx. |
| `validation.py`, `summary.py` | Contrôles de `fds_validate_input` et `fds_summarize_input` (purs). |
| `results.py`, `slices.py` | Lecteur des CSV FDS ; index `CHID.smv` et lecteur des slices `.sf` ([ADR 0006](adr/0006-own-slice-reader.md)). |
| `hrrcheck.py` | HRR obtenu face au HRR prescrit par les brûleurs (`hrr_check`, [ADR 0013](adr/0013-hrr-check.md)). |
| `comparison.py` | Une colonne de plusieurs calculs alignée sur les instants de la référence ([ADR 0011](adr/0011-comparing-runs.md)). |
| `plots.py` | Graphiques PNG : courbes au cours du temps et cartes de slices planes, avec matplotlib ([ADR 0018](adr/0018-charts-as-images.md)). |
| `report.py` | Rapport d'étude : texte Markdown et graphiques à partir des lecteurs ci-dessus, dossier du rapport ([ADR 0019](adr/0019-study-report.md)). |
| `runner.py`, `outfile.py` | Contrôles avant lancement et processus FDS ; parseur de `CHID.out` ([ADR 0007](adr/0007-running-fds-from-the-server.md)). |
| `steps.py` | Vitesse et temps restant à partir de `CHID_steps.csv` (`fds_get_status`). |
| `inputedit.py` | Fixe ou retire un paramètre d'un fichier d'entrée en conservant le reste du texte (reprise, [ADR 0012](adr/0012-restart-edits-the-input-file.md) ; `fds_edit_input`). |
| `casebuilder.py` | Fichier d'entrée d'un feu de local à partir d'une description structurée (`fds_build_case`, [ADR 0016](adr/0016-case-builder.md)). |
| `vehicles.py` | Courbe de feu de véhicule et HF des batteries, avec leurs sources ([ADR 0021](adr/0021-vehicle-design-fires.md)). |
| `variants.py` | Variante d'un fichier d'entrée : nouveau CHID, paramètres modifiés, taille des mailles (`fds_create_variant`, [ADR 0017](adr/0017-case-variants.md)). |
| `files.py` | Liste un dossier du workspace, lit et écrit les fichiers `.fds` pour les clients sans accès aux fichiers ([ADR 0015](adr/0015-tools-write-input-files.md)). |
| `guide.py` | Sujets de `fds_get_guide` (`data/guide/*.md`). |
| `tools/` | Couche MCP : enregistrement, confinement au dossier de travail (`PathPolicy`), un module par famille d'outils. |
| `server.py`, `http.py`, `config.py` | Ligne de commande, stdio et HTTP streamable derrière le jeton, réglages. |

Règles neutres vis-à-vis du client pour chaque outil
([ADR 0003](adr/0003-client-neutral-tools-and-http.md)) : un outil plutôt qu'une
resource ou un prompt, préfixe `fds_`, paramètres typés simples avec énumérations,
descriptions autonomes, sortie structurée compacte avec listes bornées, chemins soumis
à la politique du dossier de travail, aucune ligne de commande acceptée du client.
