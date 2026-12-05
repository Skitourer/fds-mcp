#!/usr/bin/env bash
# Start munge, the Slurm controller and node daemons, then sshd in the foreground.
set -euo pipefail
# The daemons log to files: show them if one fails to start.
trap 'tail -n 30 /var/log/slurm/*.log >&2' ERR

install -o fds -m 600 /keys/authorized_keys /home/fds/.ssh/authorized_keys
# /run is empty in a fresh container: munged needs its socket folder.
install -d -o munge -g munge -m 755 /run/munge
runuser -u munge -- /usr/sbin/munged
slurmctld
slurmd
exec /usr/sbin/sshd -D -e
