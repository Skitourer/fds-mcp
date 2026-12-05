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

## Calculs distants

!!! note "Testé sur un cluster Slurm à un nœud"
    Chaque modification est testée sur un vrai cluster Slurm à un nœud, dans un
    conteneur (vrais `ssh`, `scp`, `sbatch`, `squeue`, `scancel` ;
    [ADR 0027](adr/0027-remote-runs-against-a-slurm-container.md)), pas sur un cluster
    de production. Si vous en utilisez un, signalez dans une issue sa configuration
    (ordonnanceur, lanceur MPI, mode de connexion) et ce qui a marché ou non.

Les gros cas peuvent tourner sur un serveur de calcul (un cluster HPC avec Slurm, ou une
grosse machine atteinte en SSH) plutôt que sur la machine du serveur MCP. La cible se
configure sur le serveur seulement :

| Variable | Défaut | Signification |
|---|---|---|
| `FDS_MCP_REMOTE_HOST` | aucune (pas de cible distante) | Destination SSH : `utilisateur@hôte` ou un alias de `~/.ssh/config`. |
| `FDS_MCP_REMOTE_DIR` | obligatoire | Dossier absolu sur le serveur distant ; chaque dossier de cas local y a un sous-dossier. |
| `FDS_MCP_REMOTE_SCHEDULER` | `slurm` | `slurm` (`sbatch`, `squeue`, `scancel`) ou `ssh` (lancé avec `nohup`). |
| `FDS_MCP_REMOTE_SETUP` | aucune | Ligne shell exécutée avant FDS, par exemple `module load fds/6.11.2`. |
| `FDS_MCP_REMOTE_FDS`, `FDS_MCP_REMOTE_MPIEXEC` | `fds`, `mpiexec` | Commandes sur le serveur distant. |
| `FDS_MCP_SLURM_PARTITION`, `FDS_MCP_SLURM_ACCOUNT` | aucune | Partition et compte Slurm des jobs. |
| `FDS_MCP_SLURM_OPTIONS` | aucune | Autres options `#SBATCH` exigées par le site, séparées par des espaces, sous la forme `--nom=valeur` : `--qos=normal --mem-per-cpu=2G --constraint=skylake`. Nom du job, tâches, processeurs par tâche, durée, sortie, partition et compte sont refusés (fixés par fds-mcp-server). |
| `FDS_MCP_SSH`, `FDS_MCP_SCP` | `ssh`, `scp` | Clients OpenSSH, avec des options si besoin (`ssh -F /chemin/config`). |

SSH fonctionne en mode batch : la clé (ou un agent SSH) doit permettre à
`ssh -o BatchMode=yes <hôte>` de se connecter sans mot de passe, depuis le compte qui
fait tourner le serveur MCP. Les hôtes et les commandes ne sont jamais choisis par le
client.

- `fds_run_simulation(path, target="remote", wall_time_min=…, mpi_processes=…)` écrit
  `CHID.job.sh` à côté du fichier d'entrée (directives Slurm, ligne de préparation,
  `OMP_NUM_THREADS`, `mpiexec -n N fds`), l'envoie avec le fichier d'entrée, le soumet
  et enregistre le job dans `CHID.remote.json`. Le nombre de processeurs du serveur MCP
  ne limite pas les calculs distants ; l'ordonnanceur refuse un job trop gros pour le
  cluster. Les fichiers avec `&CATF` sont refusés (seul le fichier d'entrée est
  envoyé).
- `fds_get_status` interroge l'ordonnanceur : `queued` tant que le job attend, puis
  `running` ; les sorties texte (`.out`, `_steps.csv`, `_hrr.csv`, `_devc.csv`, `.log`)
  sont rapatriées à chaque appel, toutes les sorties `CHID*` une fois le job terminé. Un
  job qui se termine sans le message final de FDS (limite de temps, panne de nœud) est
  `failed`. Les outils de résultats, de graphiques et de rapport lisent ensuite les
  fichiers rapatriés.
- `fds_stop_simulation` annule un job en attente, ou crée `CHID.stop` à distance.
- Le dossier distant est conservé : une reprise (`restart=true`) y retrouve ses fichiers
  de reprise. `CHID.remote.json` garde le job d'un redémarrage du serveur à l'autre.

### Connexion et réglages du site

- **Machine de rebond** : quand le cluster s'atteint par une passerelle, déclarez-la
  dans `~/.ssh/config` et utilisez l'alias comme `FDS_MCP_REMOTE_HOST` :

    ```text
    Host cluster
        HostName login.cluster.example.org
        User me
        ProxyJump gateway.example.org
    ```

- **Code à usage unique à chaque connexion** (double authentification) : le mode batch
  ne peut pas le saisir. Faites partager une connexion par OpenSSH : ajoutez dans le
  même bloc `Host`

    ```text
        ControlMaster auto
        ControlPath ~/.ssh/cm-%r@%h-%p
        ControlPersist 12h
    ```

    puis ouvrez la connexion une fois à la main (`ssh cluster`, code saisi), avant
    d'utiliser les calculs distants. Chaque appel du serveur passe par elle jusqu'à son
    expiration. Il faut pour cela un client Linux ou macOS : le client OpenSSH de Windows
    ne partage pas les connexions.

- **Lanceur** : beaucoup de sites Slurm demandent `srun` plutôt que `mpiexec` :
  `FDS_MCP_REMOTE_MPIEXEC=srun` (le script lance `srun -n N fds`).

- **Options du site** : un job refusé (`sbatch: error: …`) signale souvent une option
  obligatoire (`--qos`, `--mem-per-cpu`, `--constraint`) : ajoutez-la à
  `FDS_MCP_SLURM_OPTIONS`.

### Limites

- Ordonnanceurs : Slurm, ou aucun (SSH direct). PBS Pro, LSF et SGE ne sont pas encore
  pris en charge.
- Le serveur distant tourne sous Linux avec bash ; les serveurs de calcul Windows ne
  sont pas pris en charge.
- Un seul compte cluster par serveur MCP : sur un serveur partagé en HTTP, les calculs
  de tous les utilisateurs partent sur ce compte.
- Toutes les sorties sont rapatriées à la fin du calcul, gros fichiers de coupes
  compris, ce qui peut être long sur une liaison lente.
- Les dossiers distants ne sont jamais supprimés : nettoyez `FDS_MCP_REMOTE_DIR` de
  temps en temps.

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
[ADR 0012](adr/0012-restart-edits-the-input-file.md),
[ADR 0020](adr/0020-remote-runs-over-ssh.md).
