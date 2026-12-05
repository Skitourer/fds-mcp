# ADR 0018 – Charts returned as images

- Status: accepted (2026-12)
- Context: in a web chat (Open WebUI, claude.ai) the user does not see the output files.
  Numbers and bounded lists tell the model what happened, but an engineer checks a
  curve or a smoke layer by looking at it. Open WebUI, Claude and VS Code show the
  images a tool returns (MCP `ImageContent`); models that do not read images still get
  the numbers.
- Decision: two read-only tools, `fds_plot_results` (HRR or DEVC columns over time,
  1 to 4 runs, optional threshold line) and `fds_plot_slice` (colour map of a plane
  slice at the output time nearest to the one asked, every mesh on one scale), return
  a JSON summary as text, then a PNG of 800 × 450 pixels. They use matplotlib, a
  normal dependency (with numpy and pillow, about 30 MB installed), through its
  object API (`Figure`, no `pyplot` global state, safe in a server), imported only
  when a chart is drawn. The pure module `plots.py` renders; `slices.read_plane`
  extracts the plane.
- Consequences: `uvx fds-mcp-server` installs more, once; charts work in every
  client without an extra; images are never written to the workspace (a study
  report, next step, will write them next to the case).
- Rejected: an optional `[plots]` extra (one more step for the user, a tool that may
  be missing); SVG (not accepted as images by several clients); hand-drawn PNG
  without a plotting library (axes and text are a library's job); a `plot` flag on
  `fds_read_results` and `fds_read_slice` (mixed outputs, harder for small models to
  choose).
