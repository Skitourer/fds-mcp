# ADR 0014 – File d'attente de calculs en mémoire

- Statut : accepté (2026-12)
- Contexte : `fds_run_simulation` refusait un lancement quand `FDS_MCP_MAX_JOBS`
  calculs tournaient, donc une série (étude de sensibilité au maillage, variantes)
  obligeait le client à revenir lancer chaque calcul à son tour.
- Décision : un calcul contrôlé à la soumission est mis en file d'attente au lieu
  d'être refusé (état `queued`, `queue_position`) ; un thread démon du `JobManager`
  lance les calculs en attente dans l'ordre de soumission dès qu'une place se libère
  (vérifié chaque seconde) et s'arrête quand la file est vide. Au plus 20 calculs en
  attente ; un même fichier ne peut pas être en file deux fois ; `fds_stop_simulation`
  retire un calcul de la file ; un calcul que FDS ne peut pas lancer à son tour est
  signalé `failed` avec la raison.
- Conséquences : ni nouvel outil ni nouveau paramètre (ADR 0003). La file n'existe
  qu'en mémoire : perdue si le serveur s'arrête, comme l'était déjà le suivi des
  processus (les calculs lancés continuent et sont reconstruits à partir de leurs
  fichiers). `restart` et `t_end` modifient le fichier d'entrée à la soumission.
- Rejeté : une file enregistrée sur disque (un serveur relancé avec d'autres réglages
  ou un autre workspace lancerait des calculs périmés, et les serveurs stdio s'arrêtent
  avec leur client) ; lancer les calculs en attente seulement quand un client appelle
  un outil (la série s'arrêterait dès que le client ne relance plus de requêtes) ; un
  paramètre `queue` optionnel (refuser n'est jamais ce que veut l'appelant).
