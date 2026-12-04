# ADR 0015 – Tools write input files

- Status: accepted (2026-12)
- Context: web chats, including self-hosted ones on a company network (Open WebUI,
  LibreChat with an internal model), reach the server over HTTP and have no access to
  its files: they could validate and run cases but not create or change them.
- Decision: four tools. `fds_list_files` (one folder: subfolders, `.fds`, cases by
  CHID) and `fds_read_input` (500 lines at a time) read; `fds_write_input` writes a
  whole `.fds` and `fds_edit_input` sets or removes one parameter of one record (by
  ID, line, or the only record of its group) through `inputedit.py`. Both return the
  validation and write even with errors, so the client can fix the file. Only `.fds`
  names accepted by the runner, inside the workspace, at most 1 MB, LF line ends;
  replacing needs `overwrite=true` and keeps one `NAME.fds.bak`; a file running or
  queued is refused (a queued run reads its file when it starts).
- Consequences: 13 tools instead of 9 (ADR 0003 asks for few): kept because each is
  one plain action that small models call reliably. Indexed parameters
  (`MATL_ID(1,1)`) are changed by rewriting the file.
- Rejected: one `fds_files` tool with an action enum (harder for small models to fill
  correctly); accepting any file type (only input files are needed, outputs are read
  by the result tools); refusing to write a file with errors (the client loses its
  work and cannot fix it step by step).
