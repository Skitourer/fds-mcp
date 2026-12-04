# ADR 0009 – Site de documentation avec Zensical, une construction par langue

- Statut : acceptée (2026-12)
- Contexte : les conventions prévoient un site bilingue MkDocs Material avec
  mkdocs-static-i18n. Material for MkDocs est en maintenance (correctifs jusqu'en
  2027-05) ; son successeur Zensical, de la même équipe, ne gère pas encore les sites
  multilingues ni mkdocs-static-i18n (l'internationalisation est dans sa feuille de
  route).
- Décision : Zensical (dépendance de développement), un site par langue : `docs/en/`
  (source) et `docs/fr/` (miroir, mêmes fichiers et titres), `zensical.toml` et
  `zensical.fr.toml`, construits par `scripts/build_docs.py` (`uv run poe docs`, mode
  strict) dans `site/` et `site/fr/`, reliés par le sélecteur de langue du thème
  (`extra.alternate`). La CI construit le site à chaque PR ;
  `.github/workflows/docs.yml` le publie sur GitHub Pages depuis `main`. Le README
  devient une page d'entrée courte ; les ADR sont dans `docs/<langue>/adr/`.
- Conséquences : deux fichiers de configuration à tenir alignés (les titres de
  navigation diffèrent) ; une page absente dans une langue n'est détectée par la
  construction stricte que si un lien y mène. Pas de référence d'API générée : les
  outils sont l'API et sont décrits dans le guide.
- Rejetées : Material for MkDocs avec mkdocs-static-i18n (fin de maintenance en 2027) ;
  le wrapper tiers zensical-i18n (jeune, une dépendance de plus pour un script
  d'environ 30 lignes) ; attendre l'i18n de Zensical (pas de date).
