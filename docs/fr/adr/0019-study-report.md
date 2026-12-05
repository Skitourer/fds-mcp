# ADR 0019 – Rapport d'étude

- Statut : accepté (2026-12)
- Contexte : une étude menée dans un chat ne laisse rien une fois la conversation
  fermée, et l'utilisateur d'un chat web ne peut pas ouvrir les fichiers de sortie. Les
  ingénieurs ont besoin d'un document à conserver et à joindre à une note, construit de
  la même façon à chaque fois.
- Décision : `fds_write_report` prend 1 à 4 calculs (cas principal en premier) et écrit
  `CHID_report/report.md` avec ses graphiques PNG à côté du cas principal. Le module pur
  `report.py` l'assemble à partir des lecteurs existants : résumé et D*/dx, contrôles du
  fichier d'entrée, état du calcul d'après `CHID.out`, `hrr_check`, courbes du HRR et
  des capteurs sur tous les calculs (8 capteurs au plus) avec tableaux et franchissements
  de seuils facultatifs, cartes des slices planes du cas principal au dernier instant de
  sortie (4 au plus), et « points à vérifier » (maillage grossier, calculs partiels,
  erreurs dans le fichier d'entrée, HRR éloigné du HRR prescrit). Le dossier du rapport
  est réécrit à chaque appel et refusé s'il contient d'autres fichiers. Le texte est en
  anglais comme toutes les sorties d'outils ; l'outil le renvoie aussi (coupé au-delà de
  12 000 caractères).
- Conséquences : un appel en fin d'étude ; le client peut traduire ou commenter le
  texte ; les conclusions restent celles de l'ingénieur (le rapport le dit).
- Rejetées : HTML ou PDF (plus lourds, le Markdown se convertit vers les deux) ; un
  rapport écrit par le modèle seul (les nombres peuvent s'écarter des fichiers) ; un
  rapport par calcul (la comparaison est le cœur d'une étude).
