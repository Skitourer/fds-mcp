# Parcs de stationnement : propagation et accélérateurs

`fds_build_case` peut modéliser la propagation du feu de voiture en voiture et les
accélérateurs (jet fans) d'un parc de stationnement. L'extraction de fumée passe
par `mechanical_vents` ([Détection, sprinklers et désenfumage](protection.md)). Les
valeurs sans défaut sûr sont obligatoires ; chaque valeur par défaut peut être
changée. L'outil renvoie ses hypothèses avec le résultat.

## Propagation entre véhicules

Chaque véhicule de `vehicles` s'enflamme de l'une de deux façons :

| Champ | Défaut | Signification |
|---|---|---|
| `ignition_time_s` | 0 | inflammation à un instant fixé, par exemple un délai après la première voiture |
| `ignition_heat_flux_kw_m2` | aucun (obligatoire pour la propagation) | inflammation quand le flux reçu atteint cette valeur |
| `ignition_delay_s` | 0 | avec un seuil de flux, temps entre le seuil atteint et l'inflammation |

Il n'y a pas de seuil par défaut : le flux qui enflamme une voiture dépend de la
voiture et du scénario, c'est une valeur de dimensionnement de l'étude. Un cas
demande un `fire` ou une voiture enflammée à un instant pour lancer la propagation.

Pour une voiture enflammée par le flux, le serveur écrit :

- un `&DEVC QUANTITY='GAUGE HEAT FLUX'` au centre de chaque face exposée (dessus et
  côtés qui ne touchent ni un mur ni une autre voiture), avec le seuil en `SETPOINT` ;
- un `&CTRL FUNCTION_TYPE='ANY'` sur ces capteurs et, avec un délai, un
  `&CTRL FUNCTION_TYPE='TIME_DELAY'` à sa suite ;
- le brûleur et les faces HF en vents activés par ce contrôle (`CTRL_ID`).

FDS démarre la rampe d'un vent à son activation : la voiture suit la courbe de feu
de référence à partir de sa propre inflammation ([Feux de véhicules](vehicle-fires.md)).
Le contrôle `VEHICLE_n_IGNITION` apparaît dans les `activations` de
`fds_read_results` avec son instant.

## Accélérateurs (`jet_fans`)

| Champ | Défaut | Signification |
|---|---|---|
| `id`, `x`, `y`, `z` | obligatoire | centre de l'accélérateur, m |
| `direction` | obligatoire | sens de l'air : `+x`, `-x`, `+y`, `-y` |
| `flow_m3_s` | obligatoire | débit volumique, d'après la fiche technique |
| `section_m` | obligatoire | côté de la sortie carrée, m |
| `length_m` | 2 m | défaut du projet, pas d'une norme : le bloc que l'écoulement contourne |
| `activation_time_s` | aucun | démarrage à cet instant |
| `detector_id` | aucun | démarrage au déclenchement de ce détecteur ou sprinkler |
| `ramp_time_s` | 1 s | temps pour atteindre le débit, défaut FDS `TAU_V` |

Un accélérateur est un `&OBST` avec deux `&VENT` : l'extrémité amont aspire le débit
(`VOLUME_FLOW` positif) et l'extrémité aval le souffle (négatif). Le bloc est calé
sur la grille ; le débit est conservé et la vitesse de sortie est donnée dans les
notes. Il doit laisser de l'air à ses deux extrémités et ne pas toucher les voitures.

## Hypothèses

- Le flux est contrôlé au centre de chaque face exposée seulement ; une jauge froide
  (`GAUGE HEAT FLUX`) représente la surface de la voiture.
- Une fois enflammée, une voiture suit la courbe de référence quel que soit le feu
  qui l'a enflammée.
- Un accélérateur souffle le débit donné à vitesse uniforme sur sa sortie ; la
  giration et le coefficient de poussée ne sont pas modélisés.

Voir l'[ADR 0026](adr/0026-fire-spread-and-jet-fans.md).
