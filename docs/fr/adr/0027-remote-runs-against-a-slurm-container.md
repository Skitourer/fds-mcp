# ADR 0027 – Calculs distants testés sur un conteneur Slurm

- Statut : acceptée (2026-12)
- Contexte : les calculs distants (ADR 0020) n'étaient testés que sur un faux cluster,
  donc la doc les disait expérimentaux. Un vrai cluster n'est pas joignable depuis la
  CI sans secrets.
- Décision : un job de CI `Remote runs (Slurm)` construit `ci/slurm`, un cluster Slurm
  23.11 à un nœud (paquets Ubuntu, munge, un CPU) avec sshd et FDS, sur l'image
  `openbcl/fds` épinglée, et lance les tests `slurm` avec les vrais `ssh`, `scp`,
  `sbatch`, `squeue` et `scancel`. La clé est générée dans le job puis jetée. Un seul
  CPU fait attendre un second calcul : l'annulation d'un calcul en file est testée ;
  un `MinJobAge` court teste l'état d'un calcul que Slurm a déjà oublié. Slurm 23.11
  démarre toujours son greffon cgroup : le conteneur jetable tourne donc en mode
  privilégié avec son propre espace de noms cgroup.
- Conséquences : soumission, suivi, rapatriement, arrêt propre et annulation sont
  testés à chaque PR, pour environ deux minutes de CI en plus. Un cluster de
  production (MPI sur plusieurs nœuds, règles du site, systèmes de fichiers partagés)
  n'est toujours pas testé.
- Rejetées : une image Slurm publique (non maintenue, sans FDS) ; un runner
  auto-hébergé sur un vrai cluster (secrets et une machine à maintenir).
