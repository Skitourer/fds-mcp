# ADR 0012 – Restart edits the input file

- Status: accepted (2026-12)
- Context: resuming a stopped run (or prolonging a finished one) needs
  `&MISC RESTART=.TRUE.` in the input file, and a larger `&TIME T_END` to go further;
  FDS has no command-line option for it. Until now no tool wrote an input file, and
  some clients (over HTTP) cannot edit files.
- Decision (maintainer's choice): `fds_run_simulation` gets `restart` (true sets
  `RESTART=.TRUE.`, false removes it, omitted keeps the file) and `t_end`; the server
  edits the file before validating and launching. Edits are textual (`inputedit.py`):
  only that parameter changes, the record is created before `&TAIL` if absent, every
  other byte is kept; `notes` lists the changes. Whenever the file asks for a restart,
  the launch is refused if a `CHID_n.restart` file is missing (one per mesh,
  `RESTART_CHID` honoured) or if `T_END` is not beyond the time already simulated.
- Consequences: works from every client; the file stays in restart mode until
  `restart=false`. FDS appends a restarted run to `CHID.out` and the CSV files: the
  status reads only the last run of `CHID.out` and takes the end time from the input
  file, and ignores a `CHID.out` left unchanged since the launch of the run it tracks.
- Rejected: letting the client edit the file (needs a client with file access);
  writing a copy such as `case_restart.fds` (one more file, and the `job_id` changes).
