# Lancer FDS

`fds_run_simulation` lance FDS sur un fichier `.fds` du dossier de travail et rend la
main aussitôt ; `fds_get_status` suit le calcul et `fds_stop_simulation` l'arrête
proprement.

## Réglages

Le programme est fixé par le serveur, jamais par le client :

| Variable | Défaut | Rôle |
|---|---|---|
| `FDS_EXECUTABLE` | `fds` dans le PATH | Programme FDS. |
| `FDS_MPIEXEC` | `mpiexec` dans le PATH | Lanceur MPI, utilisé quand `mpi_processes > 1` (`mpiexec -n N fds cas.fds`). |
| `FDS_MCP_MAX_JOBS` | 1 | Nombre de calculs simultanés autorisés ; les suivants sont mis en file d'attente. |

Sous Windows, lancer le serveur depuis un terminal où `fds` fonctionne (l'invite de
commandes FDS, ou après `fdsinit`) pour que FDS et Intel MPI trouvent leurs
bibliothèques. Sinon FDS s'arrête aussitôt et `fds_get_status` indique `failed`, avec la
bibliothèque manquante dans `errors`.

Sous Windows, le premier calcul parallèle (`mpi_processes > 1`) ouvre deux fenêtres du
pare-feu Windows, pour `mpiexec.exe` et `hydra_pmi_proxy.exe` (Intel MPI, dans le
dossier `bin\mpi` de FDS) : les processus MPI communiquent par des ports réseau, même
sur un seul ordinateur. Les autoriser sur les réseaux privés suffit ; Windows ne
redemande plus.

## Avant le lancement

Le calcul est refusé, avec la raison et la correction, quand :

- `fds_validate_input` trouve une erreur dans le fichier ;
- le nombre de processus enfreint les règles de FDS : plus de processus MPI que de
  maillages, plus de maillages que de processus sans `MPI_PROCESS` sur chaque `MESH`,
  un `MPI_PROCESS` au-delà du dernier processus (`ERROR(112)`, `ERROR(115)`,
  `ERROR(114)` de FDS) ;
- `mpi_processes × openmp_threads` dépasse le nombre de CPU du serveur ;
- ce fichier est déjà en cours ou en file d'attente, ou la file contient déjà 20 calculs ;
- le fichier ferait exécuter du texte par un shell à FDS ou lire des fichiers hors du
  dossier de travail (voir la [sécurité](http.md#modele-de-securite)).

Un `CHID.stop` laissé par un arrêt précédent est supprimé (FDS refuse de démarrer
avec).

## File d'attente

Quand `FDS_MCP_MAX_JOBS` calculs tournent déjà, un calcul contrôlé est mis en file
d'attente au lieu d'être refusé ([ADR 0014](adr/0014-run-queue.md)) :
`fds_run_simulation` renvoie l'état `queued` et `queue_position`, et le serveur le
lance de lui-même quand un calcul se termine, dans l'ordre de soumission. On peut
soumettre toute une série (étude de sensibilité au maillage, variantes) d'un coup, puis
la comparer avec `fds_compare_results`.

- `fds_get_status` indique `queued` et la position ; `fds_stop_simulation` retire le
  calcul de la file.
- Les contrôles ont lieu à la soumission ; `restart` et `t_end` modifient le fichier
  d'entrée tout de suite.
- Si FDS ne peut pas être lancé quand vient son tour, le calcul est `failed` avec la
  raison.
- La file vit dans la mémoire du serveur : elle est perdue si le serveur s'arrête (les
  calculs déjà lancés continuent).

## Pendant et après le calcul

- FDS tourne dans le dossier du fichier d'entrée, y écrit ses sorties et sa sortie
  console dans `CHID.log`. Il continue si le client ferme le serveur.
- `fds_get_status` combine l'état du processus, `CHID.out` et `CHID.log` : FDS 6.11
  n'affiche les erreurs d'entrée que sur sa console et se termine avec le code 0.
- `remaining_wall_s` estime le temps réel restant : la vitesse médiane des derniers
  intervalles de `CHID_steps.csv` (secondes simulées par seconde), pour qu'une pause
  ou une reprise ne la fausse pas ; null quand le calcul ne tourne pas ou que FDS n'a
  pas encore écrit assez de lignes.
- Le `job_id` est le chemin du fichier d'entrée : après un redémarrage du serveur, ou
  pour un calcul lancé à la main, `fds_get_status` reconstruit l'état à partir des
  fichiers.
- `fds_stop_simulation` crée `CHID.stop` ; FDS le vérifie à chaque pas de temps, écrit
  ses sorties et un fichier de reprise, puis s'arrête. Un calcul qui l'ignore doit être
  arrêté à la main.

## Reprendre un calcul

FDS reprend un calcul à partir de ses fichiers `CHID_n.restart` (un par maillage,
écrits à l'arrêt du calcul ou toutes les `DT_RESTART` s) quand le fichier d'entrée
contient `&MISC RESTART=.TRUE.`.

- `fds_run_simulation(path, restart=true, t_end=…)` écrit `RESTART=.TRUE.` dans `&MISC`
  (l'enregistrement est ajouté avant `&TAIL` s'il manque) et `T_END` dans `&TIME` ;
  rien d'autre ne change dans le fichier, et `notes` liste les modifications.
  `restart=false` retire `RESTART` pour repartir de 0 ; sans `restart`, le fichier est
  lancé tel quel.
- Le lancement est refusé s'il manque un fichier de reprise (`RESTART_CHID` est
  respecté) ou si `T_END` ne dépasse pas le temps déjà simulé.
- FDS ajoute le calcul repris à la suite de `CHID.out` et des CSV ; `fds_get_status`
  lit le dernier calcul et prend le temps de fin dans le fichier d'entrée.

Conception : [ADR 0007](adr/0007-running-fds-from-the-server.md),
[ADR 0012](adr/0012-restart-edits-the-input-file.md).
