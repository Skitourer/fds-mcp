# ADR 0013 – HRR obtenu comparé au HRR prescrit

- Statut : accepté (2026-12)
- Contexte : un brûleur dont le combustible ne brûle pas (feu sous-ventilé, brûleur
  obstrué ou en partie hors des maillages) donne quand même une courbe de HRR
  plausible ; s'en apercevoir demande de la comparer à HRRPUA x surface et à sa rampe,
  ce que les clients font rarement.
- Décision : la vue d'ensemble de `fds_read_results` et `fds_get_status` (calcul
  terminé ou arrêté) ajoutent `hrr_check`. La courbe prescrite additionne tous les
  brûleurs appliqués : HRR maximal issu de `fires.py`, modulé par `RAMP_Q` ou `TAU_Q`
  (tanh, ou t² s'il est négatif, 1 s par défaut, guide utilisateur FDS). La fenêtre
  commence quand le HRR prescrit dépasse la moitié de la plus grande valeur qu'il
  atteint, pour que la phase de croissance ne domine pas ; le rapport des moyennes du
  HRR obtenu et du HRR prescrit donne `as prescribed` à 10 % près, sinon `below` ou
  `above`, avec un message sur ce qu'il faut vérifier. `fds_read_results` trouve le
  fichier d'entrée dans le dossier des sorties : `CHID.fds` d'abord, puis le `.fds`
  dont le `&HEAD CHID` correspond (50 au plus examinés).
- Conséquences : ni nouvel outil ni nouveau paramètre (ADR 0003). Les cas que le
  modèle ne peut pas prévoir (pyrolyse `MATL`, `SPREAD_RATE`, HRR inconnu, pas de
  fichier d'entrée) donnent `comparable: false` avec la raison plutôt qu'un rapport
  trompeur. La tolérance de 10 % est une heuristique du projet : FDS ajuste les débits
  des brûleurs à la surface spécifiée, un brûleur qui brûle entièrement reste à
  quelques pour cent près.
- Rejeté : un paramètre fichier d'entrée sur `fds_read_results` (le dossier le
  contient presque toujours) ; comparer seulement les maxima (une fluctuation
  décide) ; un outil séparé (ADR 0003, peu d'outils).
