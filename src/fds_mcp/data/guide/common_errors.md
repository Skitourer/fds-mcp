# Frequent FDS errors and how to fix them

| Symptom | Likely cause | Fix |
|---|---|---|
| `ERROR(101): Problem with ... line` at start-up | misspelt parameter, parameter on the wrong group, missing `/` at the end of a record, unquoted string, comma inside numbers | run `fds_validate_input`; check the record at the line given |
| Unknown or undefined ID (SURF, MATL, RAMP, PROP, CTRL, DEVC) | ID referenced but never defined, or different capitalisation | define the record or fix the spelling (IDs are case sensitive) |
| Run ends after 1 s | no `T_END` on `&TIME` | set `T_END` |
| Device output constant or missing; "DEVC ... is not within any mesh" | device XYZ outside the meshes or inside a solid | move the device into the gas phase |
| `ERROR(818)` / `ERROR(820)`: VENT ... is not attached to a solid surface | vent plane floating in the gas | place the vent plane on an obstruction face or on the domain boundary |
| `ERROR(374): Numerical Instability - FDS stopped` | time step collapsed: cells with aspect ratio above 2, unrealistic HRRPUA, high-velocity jets, badly aligned meshes, many pressure zones created by thin cavities | refine or smooth the grid, reduce HRRPUA by enlarging the burner, check mesh alignment, fill unintended cavities |
| Very slow run | too many cells, unbalanced meshes, one MPI process for many meshes | coarsen where possible, balance meshes, use one MPI process per mesh |
| More MPI processes than meshes | each process needs at least one mesh | split the domain into more meshes or start fewer processes |
| Results look unphysical near the fire | D*/dx too small | refine the mesh near the fire (topic `mesh_resolution`) |

Messages starting with `ERROR` in `CHID.out` or on the console end the run;
`WARNING` messages do not.
