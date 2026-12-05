# Distances d'effets

En plein air, une étude d'incendie donne des distances d'effets plutôt qu'un ASET :
jusqu'où, autour du feu, chaque seuil thermique ou toxique est atteint, dans chaque
direction. `fds_effect_distances(directory, chid, …)` les calcule à partir des capteurs
d'un calcul terminé et renvoie une carte en plan ; `fds_write_report` ajoute une section
« Effect distances » pour les calculs qui ont des capteurs cibles. Chaque valeur
utilisée et chaque hypothèse sont renvoyées avec le résultat.

## Cibles à placer

Des lignes de capteurs à distances croissantes dans chaque direction utile, à hauteur
de cible :

```text
&DEVC ID='RAD_E_10', QUANTITY='RADIATIVE HEAT FLUX GAS', XYZ=x,y,z, ORIENTATION=-1,0,0 /
&DEVC ID='HF_E_10', QUANTITY='VOLUME FRACTION', SPEC_ID='HYDROGEN FLUORIDE', XYZ=x,y,z /
```

`RADIATIVE HEAT FLUX GAS` est une petite cible dans le gaz ; son `ORIENTATION` doit
faire face au feu. (`RADIATIVE HEAT FLUX` est une grandeur de paroi : FDS 6.11.2 la
refuse en un point du gaz.) Plus les capteurs sont rapprochés, plus les distances sont
précises.

## Seuils

| Type | Défaut | Paramètre | Source |
|---|---|---|---|
| Thermique | 3, 5 et 8 kW/m² (effets irréversibles, premiers effets létaux, effets létaux significatifs) | `thermal_thresholds_kw_m2` | arrêté du 29 septembre 2005, annexe 2 (France) |
| Toxique | aucun | `toxic_thresholds` : `gas`, `ppm`, `duration_min`, `label` | les valeurs publiées de votre réglementation (par exemple valeurs SEI/SEL, AEGL) |

Gaz : CO, CO2, HCN, HF, HCl, HBr, SO2, NO2, acroléine, formaldéhyde.

## Méthode

- Origine : `origin` [x, y], ou par défaut le centre des surfaces en feu pondéré par
  HRRPUA × aire.
- Directions : angle de chaque capteur vu de l'origine, compté de +x vers +y, regroupé
  en `sectors` secteurs égaux (8 par défaut, 45° chacun) centrés sur 0°.
- Valeur thermique d'un capteur : son flux maximal sur le calcul.
- Valeur toxique d'un capteur : sa plus forte concentration moyenne sur une fenêtre de
  `duration_min` qui commence ou finit à un instant de sortie (méthode des trapèzes ;
  0 avant le premier et après le dernier instant de sortie).
- Distance d'effet dans un secteur : distance horizontale de l'origine au capteur le
  plus éloigné qui atteint le seuil, interpolée linéairement (valeur en fonction de la
  distance) vers le capteur suivant qui ne l'atteint pas. Si le capteur le plus éloigné
  l'atteint encore, la distance est une borne inférieure, signalée par
  `beyond_last_device` (« + » dans le rapport).

## Hypothèses

Le résultat les liste dans `assumptions` (en anglais) :

- Les cibles sont les capteurs ; leur hauteur et leur orientation sont le choix de
  l'utilisateur.
- Les seuils thermiques sont comparés au flux maximal (exposition prolongée). L'arrêté
  donne aussi des seuils en dose thermique pour les expositions courtes ; ils ne sont
  pas calculés.
- Aucun exposant de charge toxique (C^n t) n'est utilisé : la concentration moyenne sur
  la durée est comparée au seuil.
- Les distances sont mesurées depuis l'origine, pas depuis le bord des flammes.

## Résultat

`origin`, `sectors`, `thresholds` (par seuil son type, son libellé, sa valeur, son
unité, sa source ou sa durée, et par secteur `direction_deg`, `devices`, `distance_m`,
`beyond_last_device`, `nearest_device_m`), `missing` (seuils sans capteur cible) avec
`hints`, `notes`, `assumptions`, puis une carte PNG : capteurs colorés par leur valeur
maximale pour le premier type de seuil, et le contour de chaque distance. Voir
[ADR 0024](adr/0024-effect-distances.md).
