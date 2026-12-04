# ADR 0016 – Constructeur de cas de feu de local

- Statut : accepté (2026-12)
- Contexte : un modèle qui écrit un fichier `.fds` complet fait des erreurs de syntaxe
  et de cohérence (maillages mal alignés, surface du brûleur hors grille donc HRR
  différent, mauvais signe de `TAU_Q`), plus encore un modèle plus petit hébergé sur
  les serveurs d'une entreprise.
- Décision : `fds_build_case` prend une description typée de l'étude la plus
  courante, un feu dans un local rectangulaire (dimensions, taille de maille visée,
  centre, côté, HRR maximal et croissance du brûleur, combustible, taux de suies et de
  CO, ouvertures dans les murs, capteurs, slices, maillages) et écrit le fichier. Le
  module pur `casebuilder.py` choisit des nombres de mailles faits des facteurs 2, 3
  et 5 (solveur de pression de FDS), découpe le local selon x, cale le brûleur et les
  ouvertures sur les lignes de la grille et calcule HRRPUA à partir de la surface calée, et traduit la
  croissance t² en `TAU_Q` négatif avec les coefficients NFPA 92 / SFPE ; les
  ajustements sont listés dans `notes`.
- Conséquences : le client remplit des champs, le serveur garantit un fichier
  cohérent ; les autres géométries partent de là et continuent avec `fds_edit_input`
  ou `fds_write_input`. Les taux de production n'ont pas de valeur par défaut : ce
  sont des choix d'ingénierie. Les combustibles sont limités à ceux que FDS 6.11.2
  accepte sans `&SPEC` (chacun lancé par un test sur FDS réel), plus `POLYURETHANE`,
  que FDS ne prédéfinit pas : il est écrit avec sa `&SPEC FORMULA` et sa chaleur de
  combustion tirées du cas de vérification FDS `couch.fds`.
- Rejeté : des modèles de fichiers à trous (aucun contrôle de cohérence) ; une
  description géométrique générale (obstacles, plusieurs locaux) dès la première
  version (un grand schéma que les petits modèles remplissent mal) ; des taux par
  défaut (un choix silencieux qui pilote les résultats de visibilité).
