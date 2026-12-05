# Car parks: fire spread and jet fans

`fds_build_case` can model fire spreading from car to car and car park jet fans.
Smoke extraction uses `mechanical_vents` ([Detection, sprinklers and smoke
control](protection.md)). Values with no safe default are required; every default
can be changed. The tool returns the assumptions with the result.

## Fire spread between vehicles

Each vehicle in `vehicles` ignites in one of two ways:

| Field | Default | Meaning |
|---|---|---|
| `ignition_time_s` | 0 | ignition at a fixed time, e.g. a delay after the first car |
| `ignition_heat_flux_kw_m2` | none (required for spread) | ignition when the received heat flux reaches this value |
| `ignition_delay_s` | 0 | with a heat flux threshold, time between reaching it and ignition |

There is no default threshold: the heat flux that ignites a car depends on the car
and the scenario, so it is a design value for the study. A case needs a `fire` or a
car ignited by time to start the spread.

The server writes, for a car ignited by heat flux:

- one `&DEVC QUANTITY='GAUGE HEAT FLUX'` at the centre of each exposed face (top and
  sides not against a wall or another car), with the threshold as `SETPOINT`;
- a `&CTRL FUNCTION_TYPE='ANY'` over those devices, and with a delay a
  `&CTRL FUNCTION_TYPE='TIME_DELAY'` after it;
- the burner and the HF faces as vents switched on by that control (`CTRL_ID`).

FDS starts the ramp of a vent when the vent switches on, so the car follows the
reference fire curve from its own ignition ([Vehicle fires](vehicle-fires.md)). The
control `VEHICLE_n_IGNITION` appears in `activations` of `fds_read_results` with its
time.

## Jet fans (`jet_fans`)

| Field | Default | Meaning |
|---|---|---|
| `id`, `x`, `y`, `z` | required | centre of the fan, m |
| `direction` | required | where the air goes: `+x`, `-x`, `+y`, `-y` |
| `flow_m3_s` | required | volume flow, from the fan data sheet |
| `section_m` | required | side of the square outlet, m |
| `length_m` | 2 m | project default, not from a standard: the block the flow goes around |
| `activation_time_s` | none | start at this time |
| `detector_id` | none | start when this detector or sprinkler activates |
| `ramp_time_s` | 1 s | time to reach the flow, FDS default `TAU_V` |

A jet fan is an `&OBST` with two `&VENT`s: the upstream end draws the flow in
(`VOLUME_FLOW` positive) and the downstream end blows it out (negative). The block
is moved to grid lines; the flow is kept and the outlet velocity is given in the
notes. It must leave air at both ends and stay clear of the cars.

## Assumptions

- The flux is checked at the centre of each exposed face only; a cold gauge
  (`GAUGE HEAT FLUX`) stands for the car's surface.
- Once ignited, a car follows the reference curve whatever fire ignited it.
- A jet fan blows the given flow with a uniform velocity over its outlet; swirl and
  the fan's thrust coefficient are not modelled.

See [ADR 0026](adr/0026-fire-spread-and-jet-fans.md).
