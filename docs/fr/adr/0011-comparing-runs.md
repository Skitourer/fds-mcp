# ADR 0011 – Comparaison de calculs avec `fds_compare_results`

- Statut : accepté (2026-12)
- Contexte : les études de sensibilité au maillage et les variantes de conception
  comparent la même colonne (HRR, un capteur) de plusieurs calculs. Les calculs
  écrivent à des instants différents (`DT_DEVC`, `DT_HRR`, pas de temps du maillage)
  et peuvent finir à des instants différents ; les aligner à la main à partir de
  `fds_read_results` était long et source d'erreurs pour un client.
- Décision : un outil en lecture seule `fds_compare_results` (logique pure dans
  `comparison.py`). Les calculs sont donnés par 2 à 4 fichiers `.fds`, comme
  `job_id` : les sorties sont lues à côté de chaque fichier avec le CHID que FDS leur
  donne. Le premier calcul est la référence ; les autres sont interpolés linéairement
  sur ses instants de sortie, sur la plage de temps couverte par tous. Par calcul :
  max, instant du max, valeur finale (sa propre plage), franchissement de seuil
  optionnel (ADR 0010) ; pour chaque autre calcul : écart absolu maximal et moyen,
  instant du maximum, écart maximal rapporté au pic de la référence. Les points
  alignés sont bornés.
- Conséquences : un outil de plus, justifié par un usage distinct de la lecture d'un
  calcul (ADR 0003). L'interpolation lisse les pics plus courts que le pas de sortie
  de la référence : prendre comme référence le calcul au pas de sortie le plus fin
  quand cela compte. Des unités différentes sont refusées.
- Rejetées : des paires `directory` + `chid` (deux listes parallèles, faciles à
  décaler) ; une interpolation sur une grille uniforme commune (ajoute des points
  qu'aucun calcul n'a écrits) ; un verdict de convergence calculé par le serveur (les
  critères d'acceptation relèvent de l'étude).
