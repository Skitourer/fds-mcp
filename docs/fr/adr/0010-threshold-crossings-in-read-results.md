# ADR 0010 – Franchissements de seuil dans `fds_read_results`

- Statut : accepté (2026-12)
- Contexte : les critères de tenabilité demandent à quel instant un capteur franchit
  une limite pour la première fois (température, visibilité, oxygène, hauteur de la
  couche de fumée). Les séries sous-échantillonnées de `fds_read_results` peuvent
  cacher le franchissement entre deux points renvoyés, et le client devait le trouver
  lui-même.
- Décision : deux paramètres typés sur `fds_read_results`, `threshold` et `crossing`
  (`above` : valeur >= seuil, `below` : valeur <= seuil). Le serveur parcourt toutes
  les lignes de la plage de temps et interpole linéairement entre la dernière ligne
  avant le franchissement et la première au-delà ; les valeurs NaN sont ignorées ; une
  colonne déjà au-delà au premier instant renvoie cet instant ; jamais atteint vaut
  `null`. Avec `column`, la série reçoit une entrée `threshold` ; sans, `crossings`
  liste toutes les colonnes des fichiers choisis, les plus précoces d'abord, puis
  celles qui ne franchissent jamais, 100 au plus.
- Conséquences : pas de nouvel outil (ADR 0003, peu d'outils) ; les limites restent
  le choix du client, le serveur ne contient aucun critère de tenabilité, qui dépend
  du code et de l'étude. Des colonnes d'unités différentes sont listées ensemble,
  chacune avec son unité : le client restreint avec `file` ou `column`.
- Rejetées : un outil `fds_check_tenability` séparé avec des critères intégrés (les
  valeurs diffèrent selon les codes et les pays) ; des instants calculés par le client
  à partir des points sous-échantillonnés (rate les pics courts).
