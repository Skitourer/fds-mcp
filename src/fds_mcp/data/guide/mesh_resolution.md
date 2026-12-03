# Mesh resolution and D*/dx

The characteristic fire diameter is

    D* = ( Q / (rho_inf * cp * T_inf * sqrt(g)) )^(2/5)

with Q the heat release rate (kW), rho_inf = 1.204 kg/m3, cp = 1.005 kJ/(kg.K),
T_inf = 293 K, g = 9.81 m/s2 (FDS User Guide, "Mesh Resolution").

D*/dx is the number of cells across the characteristic (not physical) diameter of the
fire: the more cells, the better the plume is resolved. A common practice, from the
range of the US NRC verification and validation study (NUREG-1824), reads it as:

| D*/dx | Common reading |
|---|---|
| < 4 | coarser than that validated range |
| 4 – 10 | coarse |
| 10 – 16 | moderate |
| >= 16 | fine |

The FDS User Guide warns that no single value is an "acceptable" minimum: the
resolution needed depends on the quantity of interest (near-field quantities such as
flame height or heat flux to nearby targets need more cells than far-field smoke
spread). A grid sensitivity study (same case with dx halved) is the real check. If the
HRR changes over time, so does D*/dx.

How this server computes it: Q = HRRPUA x burning area of the VENT/OBST faces that use
the SURF (or MLRPUA x REAC HEAT_OF_COMBUSTION); dx = the largest cell dimension of the
mesh that contains the fire.

Cell size needed for a given fire:

{resolution_table}

Other mesh rules:

- Prefer cubic cells: aspect ratios above 2 to 1 are a known cause of numerical
  instability (FDS User Guide).
- Abutting meshes should have cells of the same cross-section, or integer ratios
  (FDS User Guide, "Mesh Alignment"); avoid placing the fire across a mesh boundary.
- Parallel runs (MPI): give each MPI process a comparable number of cells, otherwise
  most processes sit idle waiting for the one with the largest mesh at every time step
  (FDS User Guide, "Multiple Meshes"). Split large meshes, or group small ones on one
  process with MPI_PROCESS on &MESH. fds_validate_input reports `mesh-imbalance` when
  the largest process holds 1.5 times the mean load or more (a project threshold: the
  User Guide gives no figure).
