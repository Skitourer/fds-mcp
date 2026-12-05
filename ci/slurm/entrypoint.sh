#!/usr/bin/env bash
# Start munge, the Slurm controller and node daemons, then sshd in the foreground.
set -euo pipefail

install -o fds -m 600 /keys/authorized_keys /home/fds/.ssh/authorized_keys
runuser -u munge -- /usr/sbin/munged
slurmctld
slurmd
exec /usr/sbin/sshd -D -e
