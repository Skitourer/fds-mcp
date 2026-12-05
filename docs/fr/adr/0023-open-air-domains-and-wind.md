# ADR 0023 – Domaines en plein air et vent dans le constructeur de cas

- Statut : acceptée (2026-12)
- Contexte : les feux de véhicules s'étudient aussi en plein air (parkings ouverts,
  rues, stations de recharge), où le vent pousse le panache et les fumées. Le domaine
  doit être ouvert et assez grand sous le vent ; combien est un jugement qu'aucune norme
  ne fixe.
- Décision : `fds_build_case` reçoit `outdoor` (toutes les limites du domaine sauf le
  sol sont des vents `OPEN` écrites avec `DB`), `wind` (un enregistrement `&WIND` :
  vitesse, direction d'où il vient, profil uniforme ou de Monin-Obukhov, avec les
  défauts de FDS de `Source/read.f90`) et `domain_margins`. Un module pur `outdoor.py`
  compare, par côté et par foyer, la place laissée à des multiples de la hauteur de
  flamme de Heskestad, et suggère un domaine plus grand ; les multiples (1 au vent,
  2 latéral, 5 sous le vent, hauteur 3) sont des défauts du projet, tous paramètres,
  renvoyés avec les hypothèses.
- Conséquences : un cas en plein air tient en un appel, vérifié avec FDS 6.11.2 (le
  vent entre à la vitesse fixée). Le contrôle est un avertissement, pas un refus ; il
  ignore l'inclinaison des flammes et le relief.
- Rejeté : refuser les petits domaines (l'ingénieur peut les accepter en connaissance
  de cause) ; une règle de marge présentée comme normative (aucune n'est publiée pour
  cet usage) ; relief ou bâtiments (au-delà d'un constructeur ; modifier le fichier ou
  écrire des `&OBST`).
