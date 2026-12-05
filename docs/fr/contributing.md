# Contribuer

```bash
git clone https://github.com/Skitourer/fds-mcp-server.git && cd fds-mcp-server
uv sync
uv run pre-commit install
uv run poe check     # ruff, format, pyright strict, pytest + couverture (comme la CI)
uv run poe docs      # construit ce site (anglais et français) en mode strict
```

- Partir de `main` avec une branche `<type>/<description-courte>` ; Conventional Commits
  (`feat:`, `fix:`, `docs:`…) : release-please en déduit la version suivante et le
  CHANGELOG ([ADR 0004](adr/0004-release-please-with-a-github-app.md)).
- Les règles métier vont dans des modules purs (`parser`, `validation`, `fires`…) avec
  des tests unitaires ; `tools/` reste une fine couche MCP.
- La documentation est mise à jour dans la même PR que le code : pages anglaises dans
  `docs/en/`, miroir français dans `docs/fr/` avec les mêmes fichiers et titres
  ([ADR 0009](adr/0009-zensical-one-build-per-language.md)).
- Les tests qui lancent un vrai FDS (marqueur `fds`) sont ignorés si FDS est
  introuvable (`FDS_EXECUTABLE` ou `fds` dans le PATH) : `uv run pytest -m fds`. Ils
  échouent aussitôt si ce FDS ne démarre pas ; sous Windows, les lancer depuis un
  terminal où `fds` fonctionne (après `fdsinit`). En CI,
  ils tournent dans le job `FDS (Linux)`, dans l'image Docker `openbcl/fds`
  ([ADR 0005](adr/0005-real-fds-in-ci-with-docker.md)).
- Les tests de calcul distant (marqueur `slurm`) demandent un cluster Slurm joignable
  en SSH, réglé par les variables `FDS_MCP_REMOTE_*` ; ils sont ignorés sinon. En CI,
  le job `Remote runs (Slurm)` démarre le cluster à un nœud de `ci/slurm`
  ([ADR 0027](adr/0027-remote-runs-against-a-slurm-container.md)).
- Les données de test proviennent des cas de vérification et de validation de FDS
  (NIST, domaine public) ; voir `tests/data/README.md`.
- Nouvelle version de FDS :
  `uv run python scripts/extract_namelists.py <fds>/Source FDS-x.y.z`.
- Publication : fusionner la PR de version tenue par release-please crée la release
  GitHub, qui publie sur PyPI (trusted publishing).
- Conventions pour les agents : `AGENTS.md` à la racine du dépôt.
