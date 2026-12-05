# ADR 0023 – Open-air domains and wind in the case builder

- Status: accepted (2026-12)
- Context: vehicle fires are also studied outdoors (open car parks, streets, charging
  stations), where wind drives the plume and smoke. The domain must be open and large
  enough downwind; how large is a judgement no standard fixes.
- Decision: `fds_build_case` gains `outdoor` (every domain boundary but the ground is
  an `OPEN` vent written with `DB`), `wind` (an `&WIND` record: speed, the direction
  it comes from, uniform or Monin-Obukhov profile, with the FDS defaults of
  `Source/read.f90`) and `domain_margins`. A pure module `outdoor.py` compares, per
  side and per fire, the room left with multiples of the Heskestad flame height, and
  suggests a larger domain; the multiples (1 upwind, 2 lateral, 5 downwind, height 3)
  are project defaults, all parameters, returned with the assumptions.
- Consequences: an outdoor case is one call, checked with FDS 6.11.2 (the wind enters
  at the set speed). The check is a warning, not a refusal; it ignores flame tilt and
  terrain.
- Rejected: refusing small domains (the engineer may knowingly accept them); a margin
  rule presented as normative (none is published for this use); terrain or buildings
  (beyond a builder; edit the file or write `&OBST` records).
