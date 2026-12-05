# Open-air fires and wind

`fds_build_case(…, outdoor=true, wind=…, domain_margins=…)` turns the room into an
open-air domain, for example a car burning in a car park without a roof, a street or a
charging station. Every value below can be changed; the tool returns the values it used
(`domain_check`) and the assumptions (`assumptions`).

## Domain

The room `[length, width, height]` becomes the computational domain: x from 0 to
length, y from 0 to width, z from 0 (the ground) to height. Every boundary but the
ground is open:

```text
&VENT DB='XMIN', SURF_ID='OPEN' /
&VENT DB='XMAX', SURF_ID='OPEN' /
&VENT DB='YMIN', SURF_ID='OPEN' /
&VENT DB='YMAX', SURF_ID='OPEN' /
&VENT DB='ZMAX', SURF_ID='OPEN' /
```

`openings` are not allowed in an outdoor case. Fires, vehicles, devices and slices work
as in a room.

## Wind

| Field | Default | Meaning (FDS `&WIND`) |
|---|---|---|
| `speed_m_s` | required, 0 to 50 | `SPEED`, in m/s |
| `direction_deg` | 270 | `DIRECTION`, where the wind comes from: 270 blows towards +x, 180 towards +y |
| `profile` | `uniform` | `uniform`: the same speed at every height (`L=0`); `atmospheric`: Monin-Obukhov profile |
| `reference_height_m` | 10 | `Z_REF`, height where the speed is `speed_m_s` (atmospheric) |
| `roughness_m` | 0.03 | `Z_0`, aerodynamic roughness of the ground (atmospheric) |
| `obukhov_length_m` | 100000 | `L`: negative unstable, positive stable, very large neutral (atmospheric) |

FDS 6.11.2 (`Source/read.f90`, `READ_WIND`) sets U0 = -SPEED sin(DIRECTION) and
V0 = -SPEED cos(DIRECTION) and blows this wind in through the open boundaries. The
defaults of `direction_deg`, `reference_height_m` and `roughness_m` are those of FDS.

## Domain size check

A plume bent by the wind needs room downwind, and an open boundary too close to the
fire disturbs it. For each fire (burner or vehicle) the tool computes the flame height
(Heskestad, SFPE Handbook of Fire Protection Engineering):

L = 0.235 Q^(2/5) - 1.02 D, at least D

with Q the peak HRR in kW and D the diameter of a circle with the fire's footprint area.
Each side of the domain is downwind, upwind or lateral; it should leave, from the fire's
footprint, a multiple of L:

| Field of `domain_margins` | Default | Meaning |
|---|---|---|
| `upwind` | 1 | flame heights on the side the wind comes from |
| `lateral` | 2 | flame heights on the other sides (every side without wind) |
| `downwind` | 5 | flame heights on the side the wind blows to |
| `height` | 3 | domain height, in flame heights |
| `downwind_angle_deg` | 60 | a side whose outward normal is within this angle of the wind is downwind (or upwind) |

These multiples are **project defaults, not from a standard**: set those your study
requires. When a side is short, `notes` and `domain_check` give a suggested room, rounded
up to 0.1 m, and the shift to apply to every item when the domain must grow towards
x_min or y_min. The check is a warning: the file is written anyway.

`domain_check` holds `large_enough`, `flame_heights_m` per fire, `sides` (role, fire,
available and needed room), `needed_height_m`, `suggested_room`, `suggested_shift`,
`margins` and a `message`.

## Assumptions

- Every boundary but the ground is open; the ground is inert.
- The wind direction follows the FDS convention (where it comes from).
- The uniform profile has the same speed at every height; the atmospheric profile is
  the FDS Monin-Obukhov profile.
- The flame height ignores the tilt of flames by the wind.
- The margins are project defaults, to be reviewed for each study.

See [ADR 0023](adr/0023-open-air-domains-and-wind.md).
