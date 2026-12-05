# ADR 0019 – Study report

- Status: accepted (2026-12)
- Context: a study done in a chat leaves nothing once the conversation is closed, and a
  web chat user cannot open the output files. Engineers need a document to keep and
  attach to a note, built the same way every time.
- Decision: `fds_write_report` takes 1 to 4 runs (main case first) and writes
  `CHID_report/report.md` with its PNG charts next to the main case. The pure module
  `report.py` assembles it from the existing readers: summary and D*/dx, input checks,
  run state from `CHID.out`, `hrr_check`, HRR and device curves across runs (up to 8
  devices) with tables and optional threshold crossings, maps of the main case's plane
  slices at its last output time (up to 4), and "points to check" (coarse mesh, partial
  runs, input errors, HRR off the prescribed value). The report folder is rewritten on
  each call and refused if it holds other files. The text is in English like every
  tool output; the tool also returns it (cut beyond 12,000 characters).
- Consequences: one call at the end of a study; the client can translate or comment
  the text; conclusions stay the engineer's (said in the report).
- Rejected: HTML or PDF (heavier, Markdown converts to both); a report written by the
  model alone (numbers can drift from the files); one report per run (the comparison
  is the point of a study).
