# ADR 0002 – Parseur de namelists maison, référence extraite du source FDS

- Statut : accepté (2026-12)
- Contexte : la validation a besoin du numéro de ligne de chaque enregistrement et
  paramètre, doit tolérer le texte libre entre enregistrements (ignoré par FDS) et
  connaître les groupes/paramètres valides de la version de FDS réellement utilisée.
- Décision : un petit parseur en bibliothèque standard (`parser.py`) ; la liste de
  référence est générée à partir des déclarations `NAMELIST` de `Source/*.f90` par
  `scripts/extract_namelists.py` et livrée dans `data/namelists.json` (FDS-6.11.2).
- Conséquences : aucune dépendance à l'exécution ; numéros de ligne partout ; la
  référence suit les versions de FDS en relançant un script.
- Écartés : `f90nml` (namelists Fortran génériques, pas de numéro de ligne par paramètre,
  bloque sur le texte libre FDS) ; une liste écrite à la main depuis le User Guide (dérive
  entre versions).
