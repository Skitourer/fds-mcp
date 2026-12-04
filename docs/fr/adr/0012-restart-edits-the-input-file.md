# ADR 0012 – La reprise modifie le fichier d'entrée

- Statut : accepté (2026-12)
- Contexte : reprendre un calcul arrêté (ou prolonger un calcul terminé) exige
  `&MISC RESTART=.TRUE.` dans le fichier d'entrée, et un `&TIME T_END` plus grand pour
  aller plus loin ; FDS n'a pas d'option en ligne de commande pour cela. Jusqu'ici
  aucun outil n'écrivait de fichier d'entrée, et certains clients (en HTTP) ne peuvent
  pas éditer de fichiers.
- Décision (choix du mainteneur) : `fds_run_simulation` reçoit `restart` (true écrit
  `RESTART=.TRUE.`, false le retire, absent laisse le fichier tel quel) et `t_end` ;
  le serveur modifie le fichier avant de le valider et de lancer FDS. Les
  modifications sont textuelles (`inputedit.py`) : seul ce paramètre change,
  l'enregistrement est créé avant `&TAIL` s'il manque, tout le reste est conservé à
  l'octet près ; `notes` liste les changements. Dès que le fichier demande une
  reprise, le lancement est refusé s'il manque un fichier `CHID_n.restart` (un par
  maillage, `RESTART_CHID` respecté) ou si `T_END` ne dépasse pas le temps déjà
  simulé.
- Conséquences : fonctionne depuis tous les clients ; le fichier reste en mode
  reprise jusqu'à `restart=false`. FDS ajoute un calcul repris à la suite de
  `CHID.out` et des CSV : l'état ne lit que le dernier calcul de `CHID.out`, prend le
  temps de fin dans le fichier d'entrée, et ignore un `CHID.out` inchangé depuis le
  lancement du calcul suivi.
- Rejetées : laisser le client éditer le fichier (il faut un client qui accède aux
  fichiers) ; écrire une copie comme `case_restart.fds` (un fichier de plus, et le
  `job_id` change).
