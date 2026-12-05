# ADR 0024 – Distances d'effets à partir de capteurs cibles

- Statut : acceptée (2026-12)
- Contexte : les études de feux de véhicules en plein air, comme les études de dangers
  françaises, donnent des distances d'effets pour les seuils thermiques réglementaires
  (3, 5, 8 kW/m², arrêté du 29 septembre 2005) et pour des seuils toxiques liés à une
  durée d'exposition. La valeur du résultat tient à sa méthode, qu'un relecteur doit
  pouvoir lire.
- Décision : un module pur `effects.py` et l'outil `fds_effect_distances`. Les cibles
  sont des capteurs (`RADIATIVE HEAT FLUX GAS`, `VOLUME FRACTION` d'un gaz) regroupés
  par secteur de direction autour du feu ; la distance est celle du capteur le plus
  éloigné qui atteint le seuil, interpolée vers le suivant. Les seuils thermiques ont
  par défaut les valeurs de l'arrêté ; les seuils toxiques n'ont pas de défaut. Le
  résultat renvoie les valeurs et les hypothèses, une carte en plan est tracée, et
  `fds_write_report` reçoit une section « Effect distances ».
- Conséquences : les distances demandent des lignes de capteurs, dont l'espacement fixe
  la précision ; un seuil encore atteint au dernier capteur donne une borne inférieure.
  Les doses thermiques et les exposants de charge toxique ne sont pas calculés.
- Rejeté : les slices (FDS 6.11.2 n'a pas de slice du flux reçu par une cible) ; les
  fichiers de paroi au sol (un lecteur à écrire, et le sol n'est pas la cible) ; des
  valeurs toxiques par défaut (elles dépendent de la réglementation et sont mises à jour
  à part).
