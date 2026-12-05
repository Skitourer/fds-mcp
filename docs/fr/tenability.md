# Tenabilité et ASET

`fds_check_tenability(directory, chid, …)` lit le fichier d'entrée d'un calcul terminé
(ce que mesure chaque `&DEVC`) et son `CHID_devc.csv`, puis donne, pour chaque critère
de tenabilité, le premier instant où il est atteint à chaque capteur, et l'**ASET**
(temps disponible pour l'évacuation) : le plus petit de ces instants. `fds_write_report`
ajoute la même évaluation au rapport d'étude, dans une section « Tenability (ASET) ».
Le même texte est servi aux clients MCP par `fds_get_guide(topic="tenability")`.

Le résultat aide l'ingénieur, il ne tranche pas : chaque valeur utilisée et chaque
hypothèse sont renvoyées avec lui, et chaque valeur par défaut peut être changée.

## Critères et seuils par défaut

| Critère | Capteurs lus | Atteint quand | Défaut | Paramètre | Source du défaut |
|---|---|---|---|---|---|
| Visibilité | `QUANTITY='VISIBILITY'` | valeur ≤ seuil | 10 m | `visibility_m` | Jin ; SFPE Handbook of Fire Protection Engineering ; PD 7974-6:2019 (5 m est souvent retenu pour les petits locaux connus des occupants) |
| Température des gaz | `QUANTITY='TEMPERATURE'` | valeur ≥ seuil | 60 °C | `temperature_c` | PD 7974-6:2019 |
| Flux radiatif | `QUANTITY='RADIATIVE HEAT FLUX GAS'` | valeur ≥ seuil | 2,5 kW/m² | `radiant_flux_kw_m2` | ISO 13571:2012 |
| FED, gaz asphyxiants | `QUANTITY='FED'`, ou `'VOLUME FRACTION'` de CO, HCN, CO2 en un point | dose ≥ seuil | 0,3 | `fed` | ISO 13571:2012 |
| FEC, gaz irritants | `'VOLUME FRACTION'` de HF, HCl, HBr, SO2, NO2, acroléine, formaldéhyde en un point | valeur ≥ seuil | 0,3 | `fec` | ISO 13571:2012 |

Les défauts sont des valeurs courantes de la littérature ; remplacez-les par celles de
la réglementation ou du cahier des charges applicable à l'étude.

## Formules

Dose effective fractionnelle des gaz asphyxiants (ISO 13571:2012), CO et HCN en ppm,
CO2 en %, Δt en minutes :

FED = Σ (φCO / 35 000 + φHCN^2,36 / 1,2 × 10⁶) × exp(φCO2 / 5) × Δt

Concentration effective fractionnelle des gaz irritants (ISO 13571:2012), à chaque
instant de sortie :

FEC = Σ φi / Fi

| Gaz | Fi (ppm), défaut | Noms d'espèce lus (`SPEC_ID`) |
|---|---|---|
| HCl | 1000 | `HYDROGEN CHLORIDE`, `HCL` |
| HBr | 1000 | `HYDROGEN BROMIDE`, `HBR` |
| HF | 500 | `HYDROGEN FLUORIDE`, `HF` |
| SO2 | 150 | `SULFUR DIOXIDE`, `SO2` |
| NO2 | 250 | `NITROGEN DIOXIDE`, `NO2` |
| Acroléine | 30 | `ACROLEIN` |
| Formaldéhyde | 250 | `FORMALDEHYDE` |

Chaque Fi se change avec `irritant_limits_ppm`, par exemple `{"HF": 1000}` ; les gaz non
donnés gardent le défaut. Les espèces asphyxiantes sont lues sous
`CARBON MONOXIDE`/`CO`, `HYDROGEN CYANIDE`/`HCN` et `CARBON DIOXIDE`/`CO2`.

## Hypothèses

Le résultat les liste dans `assumptions` (en anglais), et le rapport les imprime :

- Les occupants sont exposés dès l'instant 0 (allumage) à chaque capteur ; les capteurs
  à placer (chemins d'évacuation, hauteur de tête) sont le choix de l'utilisateur,
  l'ASET est le premier instant où un critère est atteint à un capteur.
- Visibilité, température et flux radiatif sont comparés instantanément à leur seuil ;
  aucune dose de chaleur (FED convective ou radiative d'ISO 13571) n'est calculée.
- La température des gaz est `QUANTITY='TEMPERATURE'` ; les capteurs `THERMOCOUPLE`,
  en retard sur le gaz, ne sont pas utilisés.
- La visibilité est la valeur sortie par FDS (son `VISIBILITY_FACTOR`, 3 par défaut
  pour des panneaux réfléchissants, réglé sur `&MISC`).
- La FED est intégrée par la méthode des trapèzes entre les instants de sortie : un
  intervalle de sortie des capteurs (`DT_DEVC`) grossier la rend moins précise. La
  baisse d'oxygène n'est pas comptée.
- Sans capteur de CO2, pas de facteur d'hyperventilation (exp(0) = 1) ; sans capteur
  de HCN, pas de HCN ; les deux sous-estiment la dose et sont signalés dans `notes`.
- Les capteurs `QUANTITY='FED'` sont lus tels que FDS les calcule (son propre modèle,
  FDS User Guide) et comparés au seuil de FED.
- Les capteurs de gaz au même `XYZ`, à 1 mm près, sont réunis en un point ; les
  capteurs de gaz sans `XYZ` ne sont pas utilisés.
- Les fractions volumiques en mol/mol sont multipliées par 10⁶ pour donner des ppm ;
  les unités ppm et % sont aussi lues, les autres sont ignorées et signalées dans
  `notes`.
- Les instants de franchissement sont interpolés linéairement entre les instants de
  sortie ; les valeurs manquantes (NaN) sont ignorées et n'ajoutent aucune dose.

## Capteurs manquants

Un critère sans capteur est listé dans `missing` avec l'enregistrement à ajouter, par
exemple

```text
&DEVC ID='VIS_1', QUANTITY='VISIBILITY', XYZ=x,y,1.8 /
&DEVC ID='CO_1', QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON MONOXIDE', XYZ=x,y,1.8 /
&DEVC ID='CO2_1', QUANTITY='VOLUME FRACTION', SPEC_ID='CARBON DIOXIDE', XYZ=x,y,1.8 /
```

Le CO n'est produit que si `&REAC` a un `CO_YIELD`. Pour une voiture électrique créée
par `fds_build_case`, ajoutez des capteurs de HF (grandeur `HYDROGEN FLUORIDE` du
constructeur) pour obtenir la FEC.

## Résultat

`aset_s` (null si aucun critère n'est atteint avant la fin du calcul),
`aset_criterion`, `aset_location`, `end_time_s`, un `message` d'une ligne, `criteria`
(seuil, unité, sens, source, premier instant et 50 positions au plus chacun, la plus
précoce d'abord), `missing`, `notes`, `thresholds` (toutes les valeurs utilisées,
défauts compris) et `assumptions`. Voir [ADR 0022](adr/0022-tenability-and-aset.md).
