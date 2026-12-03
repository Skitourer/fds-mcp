# ADR 0006 – Lecteur maison des fichiers de slices FDS

- Statut : accepté (2026-12)
- Contexte : `fds_read_slice` a besoin des valeurs des plans `&SLCF` (index
  `CHID.smv`, fichiers binaires `CHID_n_m.sf`). FDSReader (FireDynamics, référencé sur
  le wiki FDS) les lit, et bien plus.
- Décision : un petit lecteur dans `slices.py`, avec la seule bibliothèque standard
  (`struct`, `array`), pour les slices structurées (`SLCF`, `SLCC`) : enregistrements
  Fortran, little endian, format tiré de `Source/dump.f90` et `Source/read.f90` de
  FDS 6.11.2. Ses statistiques sont vérifiées contre fdsreader 1.14.0 sur de vraies
  sorties FDS.
- Conséquences : aucune nouvelle dépendance d'exécution, `uvx fds-mcp-server` reste
  léger ; les instants sont lus en flux, les grandes slices ne remplissent pas la
  mémoire. Les slices de terrain (`SLCT`) et de géométrie (`BNDS`), les fichiers de
  bord et Plot3D ne sont pas lus ; un changement de format dans une version ultérieure
  de FDS doit être suivi à la main (les sorties réelles de `tests/data/slices` et le job
  `FDS (Linux)` le détectent).
- Rejeté : fdsreader en dépendance (numpy, LGPL-3.0, une API bien plus large que trois
  statistiques par instant) ; pyfdstools (plus lourd encore).
