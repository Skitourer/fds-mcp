# ADR 0004 – Versions avec release-please et une GitHub App dédiée

- Statut : accepté (2026-12)
- Contexte : les versions et le CHANGELOG doivent suivre les Conventional Commits
  (SemVer) sans étape manuelle ; la publication PyPI lance `publish.yml` quand une
  release GitHub est publiée. Les pull requests et releases créées avec le
  `GITHUB_TOKEN` du workflow ne lancent aucun autre workflow, et les conventions
  interdisent le compte de l'utilisateur pour le robot de publication.
- Décision : `release-please.yml` exécute release-please (mode manifest, type
  `python`, tags `vX.Y.Z`, `uv.lock` mis à jour comme fichier TOML supplémentaire) avec
  un jeton d'une GitHub App dédiée (variable `RELEASE_APP_CLIENT_ID`, secret
  `RELEASE_APP_PRIVATE_KEY`). Fusionner sa PR de version crée la release, qui lance
  `publish.yml`.
- Conséquences : la PR de version passe la CI comme toute PR ; l'App a besoin des droits
  d'écriture contents, pull requests et issues (labels `autorelease: *`) sur ce seul
  dépôt ; tant que l'App n'existe pas, le workflow échoue sans effet.
- Rejeté : `GITHUB_TOKEN` (pas de CI sur la PR de version, pas de publication, et il
  faut autoriser « Allow GitHub Actions to create pull requests ») ; un jeton d'accès
  personnel (lié au compte de l'utilisateur) ; des releases manuelles (version et
  CHANGELOG qui dérivent).
