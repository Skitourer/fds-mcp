# ADR 0005 – Real FDS in CI with the openbcl/fds Docker image

- Status: accepted (2026-12)
- Context: the execution tools and the `CHID.out` parser need a real FDS, which is not
  installed in cloud sessions or on GitHub runners; until now `.out` tests used
  synthetic files. The FDS wiki ("Third-Party Tools") lists Docker images of FDS.
- Decision: a CI job `FDS (Linux)` runs in `openbcl/fds:6.11.2` (MIT Dockerfiles from
  Brandschutz Consult Leipzig, FDS-6.11.2-0-g8e4c2c4 with Intel MPI), pinned by digest.
  Tests that run FDS carry the `fds` marker and are skipped where no FDS is found
  (`FDS_EXECUTABLE` or `fds` on the PATH); the job sets `FDS_REQUIRED` so they cannot
  skip there. Real `.out` files produced with this image are committed for offline
  tests.
- Consequences: `uv run poe check` stays fast and offline; the image (~600 MB) is pulled
  only by that job; the digest is updated by hand with the FDS reference version.
  Findings: FDS exits with code 0 and writes no `CHID.out` on an input error (the
  message is only on standard error).
- Rejected: NIST Linux bundle installed in CI (large download and install script per
  run); building FDS from source (Intel oneAPI toolchain, long); a third-party image
  without pinning (unreviewed updates).
