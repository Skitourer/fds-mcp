# FDS best practices (checklist)

Case set-up

- `&HEAD CHID='name'`: letters, digits, underscores; no spaces or periods. All output
  files start with the CHID.
- `&TIME T_END=...` always: the default is 1 s.
- One `&MESH` per MPI process; meshes of similar cell counts balance the load.
- Domain faces default to inert walls: open them with
  `&VENT MB='XMIN', SURF_ID='OPEN' /` (or `DB=`, or an explicit XB plane).
- Every `SURF_ID`, `MATL_ID`, `PROP_ID`, `CTRL_ID`, `RAMP` used must be defined
  (ID matching is case sensitive).
- End the file with `&TAIL /`.

Geometry

- FDS snaps obstructions and vents to the grid: thin walls become one cell thick or
  zero thickness; check dimensions in the result.
- A VENT must be a plane (one zero dimension) attached to a solid surface or to the
  domain boundary; otherwise FDS stops (ERROR 818/820).
- Objects outside every mesh are dropped without error.

Fire

- Specify the fire as a burner: `&SURF ID='FIRE', HRRPUA=... /` on a VENT or on the top
  of an OBST, with a `RAMP_Q` or `TAU_Q` for growth.
- Take HRRPUA and the burner area from test data for the burning item; squeezing a
  large HRR onto a tiny burner gives unrealistic plume velocities.
- Check D*/dx (topic `mesh_resolution`).
- Define one `&REAC` (fuel, yields of soot and CO) consistent with the burning material.

Outputs

- Put devices (`&DEVC`) inside the domain and away from solid faces for gas-phase
  quantities; set `&DUMP DT_DEVC=...` to a useful interval.
- Request only the slices (`&SLCF`) needed: they dominate disk usage.

Running

- Test with a short `T_END` first, then the full run.
- Monitor `CHID.out` (time step, CFL); a sharply falling time step announces a
  numerical instability.
- Stop cleanly by creating an empty file `CHID.stop` in the run directory.
