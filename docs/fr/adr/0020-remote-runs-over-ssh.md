# ADR 0020 – Calculs distants par SSH (Slurm ou direct)

- Statut : accepté (2026-12)
- Contexte : les gros cas FDS tournent sur des serveurs de calcul parallèle (clusters
  HPC, souvent avec Slurm), pas sur la machine qui héberge le serveur MCP. Les
  utilisateurs y accèdent avec des clés SSH. Les outils doivent rester les mêmes pour
  tous les clients, et aucun outil ne peut accepter une ligne de commande.
- Décision : une cible distante par serveur, configurée uniquement par variables
  d'environnement (`FDS_MCP_REMOTE_HOST`, `FDS_MCP_REMOTE_DIR`,
  `FDS_MCP_REMOTE_SCHEDULER` = `slurm` ou `ssh`, ligne de préparation, commandes FDS et
  `mpiexec`, partition, compte et autres options Slurm du site). `fds_run_simulation` reçoit `target` (`local`
  ou `remote`) et `wall_time_min`. Le serveur écrit `CHID.job.sh` à partir de champs
  typés (processus, threads, durée maximale), l'envoie avec le fichier d'entrée dans un
  dossier du répertoire distant dérivé du dossier local, puis le soumet avec `sbatch`
  (Slurm) ou le lance avec `nohup` (SSH direct). `CHID.remote.json` à côté du fichier
  d'entrée garde le job, si bien qu'un redémarrage du serveur ne perd rien.
  `fds_get_status` interroge l'ordonnanceur, rapatrie les sorties texte (`.out`,
  `_steps.csv`, `_hrr.csv`, `_devc.csv`, `.log`) pendant le calcul et toutes les
  sorties `CHID*` à la fin, puis les lit comme pour un calcul local ;
  `fds_stop_simulation` crée `CHID.stop` à distance (ou annule un job en attente). SSH
  et SCP sont le client OpenSSH du système en mode batch (clés ou agent, jamais de mot
  de passe) ; chaque valeur placée dans une commande distante est validée et protégée.
- Conséquences : résultats, graphiques et rapports fonctionnent sans changement sur les
  calculs distants ; les sorties sont copiées, ce qui prend du temps pour les gros
  fichiers de coupes ; le dossier distant est conservé (les fichiers de reprise y
  restent). Les tests utilisent un faux cluster en Python et, sous Linux, un faux `ssh`
  qui exécute les commandes avec bash ; un conteneur Slurm teste les vraies
  commandes (ADR 0027).
- Rejeté : Paramiko ou AsyncSSH (une dépendance, alors que le client du système gère
  déjà clés, agents, rebonds et `~/.ssh/config`) ; un système de fichiers partagé
  seulement (pas disponible partout) ; PBS et LSF maintenant (aucun utilisateur pour
  l'instant, les commandes d'ordonnanceur sont isolées pour pouvoir les ajouter) ; une
  cible par appel donnée par le client (hôtes et commandes restent des réglages du
  serveur).
