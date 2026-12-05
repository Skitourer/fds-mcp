# ADR 0026 – Fire spread between vehicles and jet fans

- Status: accepted (2026-12)
- Context: car park studies need cars igniting one after the other and jet fans
  pushing smoke towards extraction. Spread needs FDS control logic; the received heat
  flux that ignites a car has no agreed value.
- Decision: in a pure module `carpark.py`, a vehicle gets `ignition_heat_flux_kw_m2`
  (no default) and `ignition_delay_s`: gauge heat flux devices at the centre of its
  exposed faces, an `ANY` control, an optional `TIME_DELAY` control, and burner and HF
  vents switched on by it. FDS 6.11.2 starts a vent's ramps at its activation
  (checked in `init.f90` and `wall.f90`, and with FDS). `jet_fans` are blocks with an
  inlet and an outlet vent (`VOLUME_FLOW`), flow and section required.
- Consequences: spread and ignition times come from the run (`activations`); the
  threshold stays the user's design choice. A point gauge per face can miss a hotter
  spot near an edge.
- Rejected: a default ignition flux (no source fits every car); FDS `HVAC` fans
  (many more inputs for the same momentum source); surface temperature ignition
  (`TMP_IGN`, needs material properties of the car).
