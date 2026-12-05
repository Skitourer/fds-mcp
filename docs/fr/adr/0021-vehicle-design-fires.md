# ADR 0021 – Feux de véhicules issus de sources publiques

- Statut : accepté (2026-12)
- Contexte : les utilisateurs modélisent des feux de véhicules électriques en milieu
  fermé et ouvert. La courbe de puissance est la donnée la plus discutée d'une telle
  étude, et les voitures électriques ajoutent du fluorure d'hydrogène (HF). Le projet
  est open source : chaque valeur doit venir d'une source publique et citable, jamais
  de données de client ou internes.
- Décision : `fds_build_case` reçoit `vehicles` (`car_ice`, `car_bev`), chacun un bloc
  de 4 x 1,5 x 1 m dont la face supérieure brûle selon la courbe d'une voiture récente
  du BRANZ Study Report SR 255 (2011, annexe F, pic de 8 MW), mise à l'échelle par
  `peak_hrr_kw` et décalée par `ignition_time_s`. Les deux types partagent la courbe
  car des essais en vraie grandeur (Hynynen et al. 2023, Fire Safety Journal, CC BY)
  n'ont pas trouvé d'effet significatif de l'énergie de traction sur le pic et la
  chaleur totale. Une `car_bev` dégage `battery_kwh` x `hf_mg_per_wh` de HF (20 mg/Wh
  par défaut, bas de Larsson et al. 2017, Scientific Reports, CC BY ; au-dessus des
  mesures à l'échelle du véhicule) par les côtés du bloc, selon la même courbe : FDS
  6.11.2 devenait instable avec HRRPUA et un MASS_FLUX d'espèce sur une même surface.
  Valeurs et sources sont dans `vehicles.py` et le thème de guide `vehicle_fires`.
- Mise à jour (#90) : les essais en vraie grandeur de l'INERIS (FIVE 2012) ont mesuré
  plus de HF que la valeur par défaut, et du HF aussi pour les voitures thermiques. La
  valeur de la batterie passe à 60 mg/Wh et chaque voiture dégage en plus `body_hf_kg`
  (0,8 kg par défaut) ; les deux couvrent ces essais.
- Conséquences : un cas de feu de voiture tient en un appel d'outil ; le HF se mesure
  par capteurs et coupes ; chaleur et HF totaux ont été vérifiés sur un vrai calcul
  FDS. La courbe dégage plus de chaleur (9,5 GJ) que les essais récents (5,0 à
  6,7 GJ) sur une durée plus courte ; emballement thermique, jets de flammes,
  réallumage et extinction ne sont pas modélisés.
- Rejeté : une courbe par motorisation (aucune série d'essais publique ne montre de
  différence significative) ; des courbes d'essais numérisées (licence et précision
  de la numérisation) ; le HF comme produit de la réaction (il ne vient pas du
  combustible mais de la batterie) ; la prédiction de la propagation entre voitures
  (prévue à part, #86).
