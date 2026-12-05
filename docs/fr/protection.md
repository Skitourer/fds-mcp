# Détection, sprinklers et désenfumage

`fds_build_case` peut ajouter à une pièce des détecteurs de fumée, des sprinklers et des
bouches mécaniques (extraction de fumées, amenée d'air), pour qu'une étude compare un
cas avec et sans. Les défauts sont ceux de FDS ou des valeurs citées, tous modifiables ;
les données sans défaut sûr sont obligatoires. L'outil renvoie les hypothèses avec le
résultat.

## Détecteurs de fumée (`detectors`)

| Champ | Défaut | Source |
|---|---|---|
| `id`, `x`, `y`, `z` | obligatoire | position, en général juste sous le plafond |
| `activation_obscuration_pct_m` | 3,24 %/m | défaut de FDS (`Source/read.f90`) |
| `length_m` | 1,8 m | défaut de FDS, longueur caractéristique de Heskestad du modèle de chambre |

Écrit comme un `&PROP QUANTITY='CHAMBER OBSCURATION'` et un `&DEVC` par détecteur.

## Sprinklers (`sprinklers`)

| Champ | Défaut | Source |
|---|---|---|
| `id`, `x`, `y`, `z` | obligatoire | position de la tête |
| `flow_rate_l_min` | obligatoire | fiche technique du sprinkler (facteur K et pression) |
| `drop_diameter_um` | obligatoire | diamètre médian des gouttes |
| `drop_speed_m_s` | obligatoire | vitesse des gouttes à la tête |
| `activation_temperature_c` | 68 °C | tarage courant des ampoules (ampoule rouge, EN 12259-1 / NFPA 13 classe ordinaire) |
| `rti` | 50 (m·s)^½ | borne haute des sprinklers à réponse rapide (EN 12259-1, NFPA 13) |
| `spray_angle_min_deg`, `spray_angle_max_deg` | 60°, 75° | défauts de FDS |

Écrit comme `&SPEC ID='WATER VAPOR'`, un `&PART` par diamètre de gouttes, et un `&PROP
QUANTITY='SPRINKLER LINK TEMPERATURE'` (avec `C_FACTOR=0`) et un `&DEVC` par tête. Les
pulvérisations d'eau ralentissent le calcul.

## Bouches mécaniques (`mechanical_vents`)

| Champ | Défaut | Sens |
|---|---|---|
| `id` | obligatoire | ID du `&SURF` et du `&VENT` |
| `kind` | obligatoire | `extraction` (hors de la pièce) ou `supply` (vers la pièce) |
| `face` | obligatoire | `ceiling`, `x_min`, `x_max`, `y_min`, `y_max` |
| `start`, `end` | obligatoire | selon x au plafond, le long du mur sinon (m) |
| `low`, `high` | obligatoire | selon y au plafond, hauteurs sur un mur (m) |
| `flow_m3_s` | obligatoire | débit volumique (`VOLUME_FLOW`, positif en extraction) |
| `activation_time_s` | aucun | démarre à cet instant (un `&DEVC QUANTITY='TIME'` avec `SETPOINT`) |
| `detector_id` | aucun | démarre au déclenchement de ce détecteur ou sprinkler (`VENT DEVC_ID`) |
| `ramp_time_s` | 1 s | temps de montée au débit, défaut `TAU_V` de FDS |

Sans `activation_time_s` ni `detector_id`, la bouche fonctionne dès l'instant 0. Ses
bords sont calés sur la grille (signalé) ; le débit est conservé.

## Instants de déclenchement

FDS consigne chaque changement d'état dans `CHID_devc_ctrl_log.csv`. `fds_read_results`
le renvoie dans `activations` (instant, DEVC ou CTRL, ID, déclenché, valeur qui l'a
provoqué) et `fds_write_report` les liste dans une section « Activations ».

## Avec et sans

Un cas sans extraction est une variante : `fds_create_variant` avec
`{"group": "SURF", "parameter": "VOLUME_FLOW", "value": 0, "record_id": "EXTRACT_1"}`,
puis `fds_compare_results` ou `fds_write_report` sur les deux calculs.

## Hypothèses

- Les détecteurs utilisent le modèle de chambre d'obscuration de FDS ; les sprinklers le
  modèle de température de l'élément sensible de FDS, avec une taille de gouttes par
  tête.
- Les bouches mécaniques imposent un débit volumique sur leur surface, atteint avec la
  rampe tanh de FDS ; gaines et ventilateurs ne sont pas modélisés.

Voir [ADR 0025](adr/0025-detection-sprinklers-and-smoke-control.md).
