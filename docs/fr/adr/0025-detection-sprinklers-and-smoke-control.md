# ADR 0025 – Détection, sprinklers et désenfumage dans le constructeur de cas

- Statut : acceptée (2026-12)
- Contexte : les études de bureaux et d'ERP comparent des cas avec et sans détection,
  sprinklers et extraction de fumées. Il faut pour cela plusieurs enregistrements FDS
  liés (PROP, DEVC, PART, SURF, VENT) dont les défauts comptent.
- Décision : `fds_build_case` reçoit `detectors`, `sprinklers` et `mechanical_vents`,
  dans un module pur `protection.py`. Les défauts sont ceux de FDS 6.11.2 (obscuration
  3,24 %/m, longueur 1,8 m, angles de pulvérisation, `TAU_V`) ou des valeurs citées
  (ampoules 68 °C, RTI 50 réponse rapide) ; débit, taille et vitesse des gouttes d'un
  sprinkler sont obligatoires. Les bouches démarrent à l'instant 0, à un instant donné
  (capteur TIME) ou sur un détecteur. Le journal FDS `CHID_devc_ctrl_log.csv` est lu par
  `fds_read_results` (`activations`) et le rapport.
- Conséquences : une comparaison avec/sans tient en une construction et une variante ;
  les instants de déclenchement s'obtiennent sans lire de courbes. Gaines, ventilateurs
  et pertes de charge ne sont pas modélisés (`VOLUME_FLOW` sur la bouche).
- Rejeté : les réseaux HVAC dans le constructeur (trop de données pour une description
  structurée) ; un PROP commun à tous les sprinklers (un PROP par tête garde chaque
  valeur modifiable par `fds_edit_input`).
