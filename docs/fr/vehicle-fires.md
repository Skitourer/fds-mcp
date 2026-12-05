# Feux de véhicules

`fds_build_case` place des voitures en feu, thermiques (`car_ice`) ou électriques à
batterie (`car_bev`), dans un local ou une portion de parking. Chaque voiture est un
bloc de 4 x 1,5 x 1 m posé au sol ; le brûleur sur sa face supérieure suit une courbe
publiée de feu de voiture, et la voiture dégage du fluorure
d'hydrogène (HF). Le même texte est servi aux clients MCP par
`fds_get_guide(topic="vehicle_fires")`.

## Exemple

```json
{
  "path": "car_park/ev.fds",
  "title": "Electric car next to a combustion car",
  "room": [12, 8, 3],
  "cell_size": 0.25,
  "fuel": "PROPANE",
  "soot_yield": 0.1,
  "co_yield": 0.05,
  "t_end": 4800,
  "vehicles": [
    {"kind": "car_bev", "x": 4, "y": 4, "battery_kwh": 50},
    {"kind": "car_ice", "x": 8.5, "y": 4, "ignition_time_s": 720}
  ],
  "devices": [{"id": "HF_1", "quantity": "HYDROGEN FLUORIDE", "x": 6, "y": 4, "z": 1.8}]
}
```

Le combustible et les taux de production de suies et de CO restent des choix de
l'étude, comme pour tout cas construit. L'outil renvoie, pour chaque voiture, son
bloc calé sur la grille, son HRRPUA, la fin de sa courbe, l'énergie totale et la
masse de HF.

| Champ du véhicule | Défaut | Signification |
|---|---|---|
| `kind` | obligatoire | `car_ice` ou `car_bev`. |
| `x`, `y` | obligatoires | Centre de la voiture au sol, en m. |
| `orientation` | `x` | Axe du grand côté de la voiture. |
| `peak_hrr_kw` | 8000 | Pic de la courbe ; met toute la courbe à l'échelle. |
| `ignition_time_s` | 0 | Début de la courbe, par exemple pour une deuxième voiture. |
| `ignition_heat_flux_kw_m2`, `ignition_delay_s` | aucun, 0 | Inflammation par le flux reçu à la place ([Parcs de stationnement](carpark.md)). |
| `battery_kwh` | obligatoire pour `car_bev` | Énergie nominale de la batterie. |
| `hf_mg_per_wh` | 60 | HF dégagé par Wh de batterie (essais : 20 à 200). |
| `body_hf_kg` | 0,8 | HF du reste de la voiture (fluide frigorigène, plastiques fluorés) ; 0 pour aucun. |

## Courbe de puissance de référence

| Temps après l'allumage (min) | Fraction du pic |
|---|---|
| 0 | 0 |
| 3 | 0,1625 |
| 15 | 0,1625 |
| 24 | 0,675 |
| 25 | 1 |
| 34 | 1 |
| 38 | 0,12 |
| 68 | 0 |

- Source : BRANZ Study Report SR 255 (Collier, 2011), *Car Parks – Fires Involving
  Modern Cars and Stacking Systems*, annexe F : une voiture récente, pic de 8 MW,
  brûleur de 1,5 x 4 m à 1330 kW/m² sur un bloc de 1 m de haut.
- Chaleur dégagée par toute la courbe à 8 MW : environ 9,5 GJ. Des essais en vraie
  grandeur sur des voitures récentes (trois électriques, deux thermiques ; Hynynen et
  al. 2023, *Fire Safety Journal* 139, 103829) ont dégagé 5,0 à 6,7 GJ et brûlé
  environ 90 min : la courbe est du côté de la sécurité pour la chaleur, plus courte
  dans le temps.
- Voitures électriques et thermiques partagent la courbe : dans ces essais, le pic de
  puissance et la chaleur totale dépendaient du scénario et du modèle de véhicule,
  pas significativement du type d'énergie de traction ; les voitures thermiques
  atteignaient leur pic plus tôt (rupture du réservoir).

## Fluorure d'hydrogène

- HF dégagé = `body_hf_kg` + `battery_kwh` x `hf_mg_per_wh` (batterie pour `car_bev`
  seulement), réparti dans le temps comme la courbe de puissance, émis par les côtés
  du bloc sous l'espèce FDS `HYDROGEN FLUORIDE`.
- `body_hf_kg` vaut 0,8 kg par défaut : HF du reste de la voiture, voitures
  thermiques comprises.
- `hf_mg_per_wh` vaut 60 mg/Wh d'énergie nominale de batterie par défaut ; les essais
  de feux de cellules Li-ion donnaient 20 à 200 mg/Wh (Larsson et al. 2017,
  *Scientific Reports* 7, 10018).
- Les deux valeurs par défaut couvrent les essais en vraie grandeur de l'INERIS
  (Lecocq, Bertana, Truchot, Marlair, *Comparison of the fire consequences of an
  electric vehicle and an internal combustion engine vehicle*, FIVE 2012,
  p. 183-194, HAL ineris-00973680, tableau 1), où la batterie ajoutait environ 56 et
  28 mg/Wh :

| | Électrique 1 | Diesel 1 | Électrique 2 | Diesel 2 |
|---|---|---|---|---|
| Batterie | 16,5 kWh | - | 23,5 kWh | - |
| Pic de puissance | 4,2 MW | 4,8 MW | 4,7 MW | 6,1 MW |
| Chaleur dégagée | 6,3 GJ | 6,9 GJ | 8,5 GJ | 10,0 GJ |
| HF mesuré | 1,54 kg | 0,62 kg | 1,47 kg | 0,81 kg |
| HF avec les valeurs par défaut | 1,79 kg | 0,80 kg | 2,21 kg | 0,80 kg |

- D'autres essais ont mesuré bien moins : Hynynen et al. 2023 (plus haut) ont trouvé
  120 à 859 g pour des voitures électriques de 24 à 50 kWh et 11 à 15 g pour des
  voitures thermiques. Les valeurs par défaut sont des valeurs de dimensionnement
  prudentes ; baissez-les pour une étude de sensibilité.
- Dans les essais de l'INERIS, le pic de HF de la batterie arrivait 25 à 30 min après
  l'allumage, dans le plateau de la courbe de référence, et pic de puissance et
  chaleur restaient sous la courbe de référence.
- Les capteurs et coupes de quantité `HYDROGEN FLUORIDE` donnent sa fraction
  volumique (mol/mol ; x 10⁶ pour des ppm).

## Limites

- FDS ne modélise pas l'emballement thermique de la batterie : la courbe est
  imposée. Jets de flammes, explosions et réallumages des heures plus tard sortent de
  ce modèle ; modifiez la RAMP (`fds_edit_input`) pour un pic retardé ou un second
  pic.
- L'eau des sprinklers ou de l'intervention réduit la puissance et dissout le HF ; la
  courbe suppose un feu libre.
- Propagation d'une voiture à l'autre : donnez à chaque voiture son
  `ignition_time_s`, ou un seuil de flux reçu ([Parcs de stationnement](carpark.md)).

Conception : [ADR 0021](adr/0021-vehicle-design-fires.md).
