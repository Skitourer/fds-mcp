# Single-node Slurm cluster with sshd and FDS, for the end-to-end test of remote runs
# (docs/en/adr/0027-remote-runs-against-a-slurm-container.md). CI only: throwaway, not
# hardened. Same FDS image as the FDS job, pinned by digest.
FROM openbcl/fds:6.11.2@sha256:a42ec854526830fbd2d19dfe4a017d60cfd002d37880a3f9d8ca3f7d4a8ae9cb

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        munge openssh-server slurm-wlm \
    && rm -rf /var/lib/apt/lists/* \n    && (test -f /etc/munge/munge.key || mungekey --create)

# FDS moves out of /root so that a normal user can run it; the profile script plays
# the role of a site's "module load fds".
RUN mv /root/FDS /opt/FDS \
    && printf '%s\n' \
        'export FDSBINDIR=/opt/FDS' \
        'export impihome=/opt/FDS/intelmpi' \
        'export PATH=/opt/FDS:/opt/FDS/intelmpi/bin:$PATH' \
        'export FI_PROVIDER_PATH=/opt/FDS/intelmpi/prov' \
        'export LD_LIBRARY_PATH=/usr/lib64:/opt/FDS/intelmpi/lib:${LD_LIBRARY_PATH:-}' \
        > /etc/profile.d/fds.sh

RUN useradd --create-home --shell /bin/bash fds \
    && install -d -o fds -m 700 /home/fds/.ssh \
    && install -d -o slurm /var/spool/slurmctld /var/spool/slurmd /var/log/slurm \
    && ssh-keygen -A \
    && mkdir -p /run/sshd

COPY slurm.conf cgroup.conf /etc/slurm/
COPY entrypoint.sh /usr/local/bin/entrypoint.sh

EXPOSE 22
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
