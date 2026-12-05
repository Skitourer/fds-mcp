# ADR 0027 – Remote runs tested against a Slurm container

- Status: accepted (2026-12)
- Context: remote runs (ADR 0020) were tested only against a fake cluster, so the docs
  called them experimental. A real cluster cannot be reached from CI without secrets.
- Decision: a CI job `Remote runs (Slurm)` builds `ci/slurm`, a single-node Slurm 23.11
  cluster (Ubuntu packages, munge, one CPU) with sshd and FDS on top of the pinned
  `openbcl/fds` image, and runs the `slurm` tests through the real `ssh`, `scp`,
  `sbatch`, `squeue` and `scancel`. The key is generated in the job and thrown away.
  One CPU makes a second job wait, so cancelling a pending job is tested; a short
  `MinJobAge` tests the status of a job Slurm has already forgotten. Slurm 23.11 always
  starts its cgroup plugin, so the throwaway container runs privileged with its own
  cgroup namespace.
- Consequences: submission, follow-up, copy back, clean stop and cancel are tested on
  every PR, for about two extra minutes of CI. A production cluster (MPI across nodes,
  site policies, shared file systems) is still not tested.
- Rejected: a public Slurm image (unmaintained, without FDS); a self-hosted runner on
  a real cluster (secrets and a machine to maintain).
