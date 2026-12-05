# ADR 0024 – Effect distances from target devices

- Status: accepted (2026-12)
- Context: open-air vehicle fire studies, as French hazard studies, give effect
  distances for regulatory thermal thresholds (3, 5, 8 kW/m², arrêté du 29 septembre
  2005) and for toxic thresholds tied to an exposure duration. The value of the result
  depends on its method, which a reviewer must be able to read.
- Decision: a pure module `effects.py` and the tool `fds_effect_distances`. Targets
  are devices (`RADIATIVE HEAT FLUX GAS`, gas `VOLUME FRACTION`) grouped by direction
  sector around the fire; the distance is the farthest device reaching the threshold,
  interpolated towards the next one. Thermal thresholds default to the arrêté values;
  toxic thresholds have no default. The result returns the values and the assumptions,
  a plan map is drawn, and `fds_write_report` gets an "Effect distances" section.
- Consequences: distances need lines of devices, whose spacing sets the precision; a
  threshold still reached at the last device gives a lower bound. Thermal doses and
  toxic load exponents are not computed.
- Rejected: slices (FDS 6.11.2 has no slice of the flux received by a target);
  boundary files on the ground (a reader to write, and the ground is not the target);
  default toxic values (they depend on the regulation and are updated separately).
