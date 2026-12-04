# ADR 0017 – Variantes d'un cas

- Statut : accepté (2026-12)
- Contexte : une étude se compose de plusieurs calculs d'un même cas (feu plus grand,
  autre ouverture, maillage plus fin). Sans accès aux fichiers, un client relirait le
  fichier entier et le réécrirait pour chaque variante, un aller-retour long et source
  d'erreurs, et pourrait oublier de changer le CHID : les sorties de la variante
  écraseraient alors celles du cas d'origine dans le même dossier.
- Décision : `fds_create_variant` copie un fichier d'entrée sous un nouveau nom, fixe
  `&HEAD CHID` à ce nom, applique une liste de modifications d'un paramètre chacune
  avec la même édition textuelle que `fds_edit_input`, puis divise l'`IJK` de chaque
  `&MESH` par `cell_size_factor`, le multiplicateur de la taille des mailles (0,5 :
  deux fois plus fin). Le paramètre nomme la taille des mailles parce que les modèles
  disent « deux fois plus fin » en pensant aux mailles : une première version avec un
  multiplicateur du nombre de mailles (`refine_mesh`) a reçu 0,5 pour « deux fois plus
  fin » de Mistral Small 3.2. Le module pur `variants.py` refuse une modification du
  CHID, un facteur hors de 0,125 à 10 et des nombres de mailles qui ne resteraient
  pas entiers (l'erreur liste les facteurs possibles) ; 0,333 vaut un tiers. Il
  indique les mailles avant et après, les nombres de mailles ayant d'autres facteurs
  que 2, 3 et 5, le coût attendu (mailles ÷ facteur³, pas de temps × facteur, soit
  environ facteur⁻⁴ fois plus long), et les obstructions et évents qui étaient sur la
  grille et n'y tombent plus (FDS déplacerait leurs faces, ce qui change leur taille
  et le HRR d'un brûleur).
- Conséquences : un appel par variante, commentaires et mise en page conservés ; les
  variantes passent ensuite par la file d'attente (ADR 0014) et `fds_compare_results`.
  Obstructions, évents et brûleurs gardent leurs coordonnées : le client ajuste ceux
  qui sont signalés hors de la grille.
- Rejeté : un balayage de paramètres qui écrit et lance de nombreux fichiers en un
  appel (une sortie volumineuse, et des calculs lancés sans que l'utilisateur voie
  chaque fichier) ; un affinage par taille de maille cible (des maillages de tailles
  différentes demanderaient des facteurs différents, ce qui casse l'alignement des
  maillages voisins).
