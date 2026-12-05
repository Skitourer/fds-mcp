# Feux en plein air et vent

`fds_build_case(…, outdoor=true, wind=…, domain_margins=…)` transforme la pièce en
domaine en plein air, par exemple une voiture qui brûle dans un parking sans toit, une
rue ou une station de recharge. Chaque valeur ci-dessous peut être changée ; l'outil
renvoie les valeurs utilisées (`domain_check`) et les hypothèses (`assumptions`).

## Domaine

La pièce `[length, width, height]` devient le domaine de calcul : x de 0 à length, y de
0 à width, z de 0 (le sol) à height. Toutes les limites sauf le sol sont ouvertes :

```text
&VENT DB='XMIN', SURF_ID='OPEN' /
&VENT DB='XMAX', SURF_ID='OPEN' /
&VENT DB='YMIN', SURF_ID='OPEN' /
&VENT DB='YMAX', SURF_ID='OPEN' /
&VENT DB='ZMAX', SURF_ID='OPEN' /
```

Les `openings` sont refusées dans un cas en plein air. Foyers, véhicules, capteurs et
slices fonctionnent comme dans une pièce.

## Vent

| Champ | Défaut | Sens (`&WIND` de FDS) |
|---|---|---|
| `speed_m_s` | obligatoire, 0 à 50 | `SPEED`, en m/s |
| `direction_deg` | 270 | `DIRECTION`, d'où vient le vent : 270 souffle vers +x, 180 vers +y |
| `profile` | `uniform` | `uniform` : même vitesse à toute hauteur (`L=0`) ; `atmospheric` : profil de Monin-Obukhov |
| `reference_height_m` | 10 | `Z_REF`, hauteur où la vitesse vaut `speed_m_s` (atmospheric) |
| `roughness_m` | 0,03 | `Z_0`, rugosité aérodynamique du sol (atmospheric) |
| `obukhov_length_m` | 100000 | `L` : négative instable, positive stable, très grande neutre (atmospheric) |

FDS 6.11.2 (`Source/read.f90`, `READ_WIND`) pose U0 = -SPEED sin(DIRECTION) et
V0 = -SPEED cos(DIRECTION) et fait entrer ce vent par les limites ouvertes. Les défauts
de `direction_deg`, `reference_height_m` et `roughness_m` sont ceux de FDS.

## Contrôle de la taille du domaine

Un panache couché par le vent a besoin de place sous le vent, et une limite ouverte
trop proche du foyer le perturbe. Pour chaque foyer (brûleur ou véhicule), l'outil
calcule la hauteur de flamme (Heskestad, SFPE Handbook of Fire Protection Engineering) :

L = 0,235 Q^(2/5) - 1,02 D, au moins D

avec Q le HRR de pic en kW et D le diamètre d'un cercle de même aire que l'emprise du
foyer. Chaque côté du domaine est sous le vent, au vent ou latéral ; il doit laisser,
depuis l'emprise du foyer, un multiple de L :

| Champ de `domain_margins` | Défaut | Sens |
|---|---|---|
| `upwind` | 1 | hauteurs de flamme du côté d'où vient le vent |
| `lateral` | 2 | hauteurs de flamme sur les autres côtés (tous les côtés sans vent) |
| `downwind` | 5 | hauteurs de flamme du côté où souffle le vent |
| `height` | 3 | hauteur du domaine, en hauteurs de flamme |
| `downwind_angle_deg` | 60 | un côté dont la normale sortante est à moins de cet angle du vent est sous le vent (ou au vent) |

Ces multiples sont des **défauts du projet, pas d'une norme** : fixez ceux que demande
votre étude. Quand un côté est trop court, `notes` et `domain_check` donnent une taille
suggérée, arrondie au 0,1 m supérieur, et le décalage à appliquer à chaque élément quand
le domaine doit grandir vers x_min ou y_min. Le contrôle est un avertissement : le
fichier est écrit quand même.

`domain_check` contient `large_enough`, `flame_heights_m` par foyer, `sides` (rôle,
foyer, place disponible et nécessaire), `needed_height_m`, `suggested_room`,
`suggested_shift`, `margins` et un `message`.

## Hypothèses

- Toutes les limites sauf le sol sont ouvertes ; le sol est inerte.
- La direction du vent suit la convention de FDS (d'où il vient).
- Le profil uniforme a la même vitesse à toute hauteur ; le profil atmosphérique est
  le profil de Monin-Obukhov de FDS.
- La hauteur de flamme ignore l'inclinaison des flammes par le vent.
- Les marges sont des défauts du projet, à revoir pour chaque étude.

Voir [ADR 0023](adr/0023-open-air-domains-and-wind.md).
