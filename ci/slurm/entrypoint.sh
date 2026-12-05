#!/usr/bin/env bash
# Start munge, the Slurm controller and node daemons, then sshd in the foreground.
set -euo pipefail
# The daemons log to files: show them if one fails to start.
trap 'tail -n 30 /var/log/slurm/*.log >&2' ERR

# cgroup v2 forbids processes in a cgroup whose controllers are delegated: move this
# shell to a child cgroup, then delegate every controller (as docker-in-docker does).
mkdir -p /sys/fs/cgroup/init
echo $$ > /sys/fs/cgroup/init/cgroup.procs
sed -e 's/ / +/g' -e 's/^/+/' < /sys/fs/cgroup/cgroup.controllers \
    > /sys/fs/cgroup/cgroup.subtree_control
# slurmd puts its step daemons under system.slice, which systemd would have made.
mkdir -p /sys/fs/cgroup/system.slice

install -o fds -m 600 /keys/authorized_keys /home/fds/.ssh/authorized_keys
# /run is empty in a fresh container: munged needs its socket folder.
install -d -o munge -g munge -m 755 /run/munge
runuser -u munge -- /usr/sbin/munged
slurmctld
slurmd
exec /usr/sbin/sshd -D -e
