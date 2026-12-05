# ADR 0026 – Propagation entre véhicules et accélérateurs

- Statut : acceptée (2026-12)
- Contexte : les études de parcs de stationnement demandent des voitures qui
  s'enflamment l'une après l'autre et des accélérateurs qui poussent la fumée vers
  l'extraction. La propagation demande la logique de contrôle de FDS ; le flux reçu
  qui enflamme une voiture n'a pas de valeur reconnue.
- Décision : dans un module pur `carpark.py`, un véhicule reçoit
  `ignition_heat_flux_kw_m2` (sans défaut) et `ignition_delay_s` : des capteurs de
  flux (jauge) au centre de ses faces exposées, un contrôle `ANY`, un contrôle
  `TIME_DELAY` facultatif, et des vents brûleur et HF activés par lui. FDS 6.11.2
  démarre les rampes d'un vent à son activation (vérifié dans `init.f90` et
  `wall.f90`, et avec FDS). Les `jet_fans` sont des blocs avec un vent d'entrée et un
  vent de sortie (`VOLUME_FLOW`), débit et section obligatoires.
- Conséquences : la propagation et les instants d'inflammation viennent du calcul
  (`activations`) ; le seuil reste un choix de dimensionnement de l'utilisateur. Une
  jauge ponctuelle par face peut manquer un point plus chaud près d'une arête.
- Rejetées : un flux d'inflammation par défaut (aucune source ne convient à toutes
  les voitures) ; les ventilateurs `HVAC` de FDS (bien plus d'entrées pour la même
  source de quantité de mouvement) ; l'inflammation par température de surface
  (`TMP_IGN`, demande les propriétés des matériaux de la voiture).
