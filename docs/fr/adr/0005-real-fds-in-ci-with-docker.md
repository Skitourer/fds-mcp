# ADR 0005 – Un vrai FDS en CI avec l'image Docker openbcl/fds

- Statut : accepté (2026-12)
- Contexte : les outils d'exécution et le parseur de `CHID.out` ont besoin d'un vrai
  FDS, absent des sessions cloud et des runners GitHub ; jusqu'ici les tests de `.out`
  utilisaient des fichiers synthétiques. Le wiki FDS (« Third-Party Tools ») référence
  des images Docker de FDS.
- Décision : un job de CI `FDS (Linux)` tourne dans `openbcl/fds:6.11.2` (Dockerfiles
  MIT de Brandschutz Consult Leipzig, FDS-6.11.2-0-g8e4c2c4 avec Intel MPI), épinglée
  par empreinte (digest). Les tests qui lancent FDS portent le marqueur `fds` et sont
  ignorés là où aucun FDS n'est trouvé (`FDS_EXECUTABLE` ou `fds` dans le PATH) ; le job
  définit `FDS_REQUIRED` pour qu'ils ne puissent pas y être ignorés. Des `.out` réels
  produits avec cette image sont versionnés pour les tests hors ligne.
- Conséquences : `uv run poe check` reste rapide et hors ligne ; l'image (~600 Mo)
  n'est téléchargée que par ce job ; l'empreinte est mise à jour à la main avec la
  version de référence de FDS. Constats : FDS sort avec le code 0 et n'écrit pas de
  `CHID.out` en cas d'erreur dans le fichier d'entrée (le message n'est que sur la
  sortie d'erreur).
- Rejeté : bundle Linux du NIST installé en CI (gros téléchargement et script
  d'installation à chaque exécution) ; compilation de FDS (chaîne Intel oneAPI, longue) ;
  une image tierce non épinglée (mises à jour non relues).
