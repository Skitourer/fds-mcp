# ADR 0007 – Lancement de FDS depuis le serveur

- Statut : acceptée (2026-12)
- Contexte : `fds_run_simulation`, `fds_get_status` et `fds_stop_simulation` doivent
  lancer et suivre des calculs de plusieurs heures ou jours depuis n'importe quel
  client MCP, y compris en HTTP, sans permettre à un client d'exécuter n'importe
  quelle commande.
- Décision : `runner.py` lance le programme fixé par le serveur (`FDS_EXECUTABLE`,
  sinon `fds` dans le PATH ; précédé de `FDS_MPIEXEC -n N` quand
  `mpi_processes > 1`) sous forme de liste d'arguments, jamais via un shell, dans le
  dossier d'un fichier `.fds` du dossier de travail, détaché du serveur (nouvelle
  session / groupe de processus), sortie console dans `CHID.log`. Le `job_id` est le
  chemin du fichier d'entrée : l'état est reconstruit à partir de `CHID.out` et
  `CHID.log`, il survit donc à un redémarrage du serveur et couvre les calculs lancés
  ailleurs. Avant le lancement : erreurs de `fds_validate_input`, règles MPI de
  `Source/read.f90` (ERROR 112/114/115), nombre de CPU, `FDS_MCP_MAX_JOBS` (1 par
  défaut), et entrées qui feraient exécuter du texte par un shell à FDS
  (`&DUMP RESULTS_DIR` est passé sans guillemets à `mkdir -p`) ou lire des fichiers
  hors du dossier de travail (`&CATF OTHER_FILES`), et les noms de fichier contenant
  des caractères spéciaux du shell (un lanceur `.bat` passe par `cmd.exe` sous
  Windows). FDS reçoit l'environnement du serveur sans `FDS_MCP_TOKEN`. Arrêt =
  `CHID.stop`.
- Conséquences : pas de base de tâches ; un calcul dont le processus est mort sans
  message final dans `CHID.out` apparaît `running` après un redémarrage du serveur
  (signalé comme non suivi). Pas d'arrêt forcé : un calcul qui ignore `CHID.stop`
  s'arrête à la main.
- Rejetées : ligne de commande fournie par le client ou options de `fds_local` ; table
  des tâches en mémoire seulement (perdue à chaque redémarrage d'un client stdio) ;
  file d'attente (une machine, peu de longs calculs).
