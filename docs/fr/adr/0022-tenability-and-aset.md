# ADR 0022 – Critères de tenabilité et ASET

- Statut : acceptée (2026-12)
- Contexte : une étude de sécurité incendie se conclut par un ASET, le temps avant que
  les conditions deviennent intenables sur les chemins d'évacuation. Lire les courbes
  des capteurs une à une avec un seuil (ADR 0010) ne combine pas les gaz en une dose
  toxique, et les études de véhicules électriques des utilisateurs ont besoin des gaz
  irritants comme le HF. Le résultat doit être défendable : un relecteur doit voir
  chaque valeur et chaque hypothèse.
- Décision : un module pur `tenability.py` et l'outil `fds_check_tenability`. Le fichier
  d'entrée dit ce que mesure chaque `&DEVC` ; visibilité, température des gaz et flux
  radiatif sont comparés à leur seuil, la FED des gaz asphyxiants (CO, HCN, CO2) est
  intégrée et la FEC des gaz irritants (HF, HCl, HBr, SO2, NO2, acroléine,
  formaldéhyde) calculée avec les formules d'ISO 13571:2012, les capteurs de gaz étant
  réunis par point. Chaque défaut (cinq seuils, chaque Fi) est un paramètre ; le
  résultat renvoie les valeurs utilisées, leurs sources et la liste des hypothèses.
  `fds_write_report` reçoit une section « Tenability (ASET) » avec les mêmes valeurs
  et hypothèses.
- Conséquences : un appel donne l'ASET avec son explication ; les capteurs manquants
  sont signalés avec l'enregistrement à ajouter. Les doses de chaleur, la baisse
  d'oxygène et le déplacement des occupants ne sont pas modélisés ; l'ingénieur choisit
  où sont les capteurs et quels seuils s'appliquent.
- Rejeté : des seuils figés dans le code (les utilisateurs suivent des réglementations
  différentes) ; un calcul à partir des slices (plus lourd, et les études placent déjà
  des capteurs sur les chemins d'évacuation) ; la seule grandeur FDS `FED` (elle ne
  donne pas de FEC et cache sa formule, mais elle est lue si elle est présente).
